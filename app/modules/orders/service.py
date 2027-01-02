import hmac
import secrets

from fastapi import HTTPException
from sqlalchemy import delete, exists, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import digest
from app.db.models import Mail, Order, now
from app.modules.orders.pix import pix_code
from app.modules.orders.schemas import FileTicket, NewOrder, Ticket
from app.modules.sky.schemas import Recipe
from app.modules.sky.service import FILES, draw_print

MAIL_LIFE = 3 * 86400


def _money(cents: int) -> str:
    return f"R$ {cents // 100},{cents % 100:02d}"


def _pix_id(order: Order) -> str:
    return f"ARCANA{order.number}"


def _link(path: str, order: Order, key: str) -> str:
    # The fragment keeps the key out of the access logs of every server.
    return f"{get_settings().public_frontend_url.rstrip('/')}/ceu/{path}#{order.id}.{key}"


def _mail(db: Session, recipient: str, subject: str, body: str) -> None:
    db.add(
        Mail(
            recipient=recipient,
            subject=subject,
            body=body,
            reply_to=get_settings().seller_email,
            expires=now() + MAIL_LIFE,
        )
    )


def _find(db: Session, ticket: Ticket, lock: bool = False, seller: bool = False) -> Order:
    query = select(Order).where(Order.id == ticket.id)
    order = db.scalar(query.with_for_update() if lock else query)
    expected = (order.release_key_hash if seller else order.key_hash) if order else ""
    if order is None or not hmac.compare_digest(expected.encode(), digest(ticket.key).encode()):
        raise HTTPException(404, "Order not found")
    return order


def _require(order: Order, *statuses: str) -> None:
    if order.status not in statuses:
        raise HTTPException(409, f"order_{order.status}")


def offer_view() -> dict:
    settings = get_settings()
    return {
        "available": settings.sales_open,
        "price_cents": settings.order_price_cents or 0,
        "hours": settings.order_hours,
    }


def order_view(order: Order) -> dict:
    settings = get_settings()
    pix = None
    if order.status == "waiting" and settings.sales_open:
        pix = {
            "code": pix_code(
                settings.pix_key, settings.pix_name, settings.pix_city,
                _pix_id(order), order.price_cents,
            ),
            "receiver": settings.pix_name,
        }
    return {
        "id": order.id,
        "number": order.number,
        "price_cents": order.price_cents,
        "hours": settings.order_hours,
        "email": order.email,
        "recipe": order.recipe,
        "status": order.status,
        "pix": pix,
    }


def review_view(order: Order) -> dict:
    return {
        "number": order.number,
        "price_cents": order.price_cents,
        "email": order.email,
        "title": order.recipe["title"],
        "status": order.status,
        "pix_id": _pix_id(order),
        "created_at": order.created_at,
    }


def _had_refund(db: Session, email: str) -> bool:
    return db.scalar(
        select(exists().where(Order.email == email, Order.status == "refunded"))
    )


def create_order(db: Session, body: NewOrder) -> Order:
    """Whoever already had money back waits for the seller before seeing the Pix."""
    settings = get_settings()
    email = str(body.email).lower()
    held = _had_refund(db, email)
    buyer_key, seller_key = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    order = Order(
        key_hash=digest(buyer_key),
        release_key_hash=digest(seller_key),
        email=email,
        status="held" if held else "waiting",
        recipe=body.recipe.model_dump(mode="json"),
        price_cents=settings.order_price_cents,
    )
    db.add(order)
    db.flush()
    price = _money(order.price_cents)
    _mail(
        db, settings.seller_email,
        f"Pedido {order.number}, {price}" + (": espera sua aprovação" if held else ""),
        f"Pedido {order.number} aberto: {price}, para {order.email}.\n"
        f"Identificador do Pix: {_pix_id(order)}\n\n"
        + (
            "Este e-mail já teve um pedido devolvido. O Pix só aparece para a pessoa "
            "se você aprovar aqui:\n"
            if held
            else "Quando o valor aparecer no extrato do banco, libere o arquivo aqui:\n"
        )
        + _link("liberar", order, seller_key),
    )
    _mail(
        db, order.email, f"Seu quadro do céu, pedido {order.number}",
        f"Este é o endereço do seu pedido {order.number}, de {price}:\n"
        + _link("pedido", order, buyer_key)
        + (
            "\n\nAntes do pagamento, vamos conferir o pedido. Avisamos por e-mail quando o Pix "
            "estiver pronto."
            if held
            else "\n\nNele você encontra o Pix, avisa que pagou e, depois da conferência, "
            "baixa o arquivo."
        )
        +
        "\nSe não foi você que fez este pedido, ignore esta mensagem.",
    )
    db.commit()
    order.buyer_key = buyer_key
    return order


def claim_payment(db: Session, ticket: Ticket) -> Order:
    """The person says that the Pix was sent. Nothing is delivered because of it."""
    order = _find(db, ticket, lock=True)
    if order.status == "waiting":
        order.status = "checking"
        _mail(
            db, get_settings().seller_email, f"Pedido {order.number}: Pix avisado",
            f"{order.email} avisou que pagou {_money(order.price_cents)} "
            f"(identificador {_pix_id(order)}).\n\n"
            "Confira no extrato do banco, não em comprovante, e libere pelo link "
            "do e-mail do pedido."
        )
    db.commit()
    return order


def release_order(db: Session, ticket: Ticket) -> Order:
    """The seller found the payment. Asking twice does not send the file twice."""
    order = _find(db, ticket, lock=True, seller=True)
    if order.status != "released":
        _require(order, "waiting", "checking")
        order.status, order.released_at = "released", now()
        _mail(
            db, order.email, f"Seu céu chegou, pedido {order.number}",
            "O pagamento foi confirmado. Baixe o arquivo do seu quadro pelo link "
            "do pedido que você recebeu no primeiro e-mail.\n\n"
            "O link continua valendo se você precisar baixar de novo.",
        )
    db.commit()
    return order


def approve_order(db: Session, ticket: Ticket) -> Order:
    """The seller accepts an order that was held: now the Pix can be paid."""
    order = _find(db, ticket, lock=True, seller=True)
    if order.status != "waiting":
        _require(order, "held")
        # The days before an unpaid order is forgotten are counted from here.
        order.status, order.created_at = "waiting", now()
        _mail(
            db, order.email, f"Pedido {order.number}: o Pix está pronto",
            f"Conferimos o seu pedido. O Pix de {_money(order.price_cents)} está no "
            "link do pedido que você recebeu no primeiro e-mail.",
        )
    db.commit()
    return order


def refund_order(db: Session, ticket: Ticket) -> Order:
    """The seller sent the money back in the bank. From now on there is no file."""
    order = _find(db, ticket, lock=True, seller=True)
    if order.status != "refunded":
        _require(order, "checking", "released")
        order.status = "refunded"
        _mail(
            db, order.email, f"Pedido {order.number}: valor devolvido",
            f"Devolvemos {_money(order.price_cents)} para a conta que fez o Pix. "
            "O arquivo deste pedido não está mais disponível.",
        )
    db.commit()
    return order


def open_order(db: Session, ticket: Ticket) -> Order:
    return _find(db, ticket)


def order_file(db: Session, ticket: FileTicket) -> bytes:
    """The clean picture leaves the server only after the payment was confirmed."""
    order = _find(db, ticket)
    if order.status != "released":
        raise HTTPException(409, "order_not_released")
    recipe = Recipe.model_validate(order.recipe)
    # The drawing takes a while: the connection goes back before it starts.
    db.close()
    return draw_print(recipe, FILES[ticket.file])


def review_order(db: Session, ticket: Ticket) -> Order:
    return _find(db, ticket, seller=True)


def forget_abandoned(db: Session) -> None:
    """Orders that nobody said to have paid do not keep the e-mail of a person forever."""
    limit = now() - get_settings().order_abandoned_days * 86400
    db.execute(delete(Order).where(Order.status.in_(("held", "waiting")), Order.created_at < limit))
    db.commit()
