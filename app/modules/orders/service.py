import hmac

from fastapi import HTTPException
from pydantic import TypeAdapter
from sqlalchemy import delete, exists, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import private_key
from app.core.security import digest
from app.core.tally import add
from app.db.models import Mail, Order, User, now, uid
from app.modules.orders.pix import pix_code
from app.modules.orders.schemas import NewOrder, Ticket
from app.modules.sky.schemas import Recipe
from app.modules.sky.service import FILES, draw_print

MAIL_LIFE = 3 * 86400


RECIPE: TypeAdapter[Recipe] = TypeAdapter(Recipe)


def _called(order: Order) -> str:
    return "mapa natal" if order.recipe["model"] == "natal" else "quadro do céu"


def _money(cents: int) -> str:
    return f"R$ {cents // 100},{cents % 100:02d}"


def _pix_id(order: Order) -> str:
    return f"ARCANA{order.number}"


def _buyer_key(order: Order) -> str:
    """Made from the secret of the server, so that a later mail can carry the same link
    while the database only holds a hash. If the secret changed, the new link takes over."""
    key = private_key("order:buyer", f"{order.id}\0{order.link_turn}")
    order.key_hash = digest(key)
    return key


def _seller_key(order: Order) -> str:
    key = private_key("order:seller", order.id)
    order.release_key_hash = digest(key)
    return key


def _link(path: str, order: Order, key: str) -> str:
    # The fragment keeps the key out of the access logs of every server.
    return f"{get_settings().public_frontend_url.rstrip('/')}/ceu/{path}#{order.id}.{key}"


def _mail(
    db: Session, order: Order, recipient: str, letter: str, subject: str, body: str, url: str = "",
) -> None:
    db.add(
        Mail(
            recipient=recipient,
            subject=subject,
            body=body,
            letter=letter,
            details={
                "number": str(order.number),
                "item": _called(order),
                "price": _money(order.price_cents),
                "pix_id": _pix_id(order),
                "buyer": order.email,
                "validity": f"{get_settings().order_link_days} dias",
                "url": url,
            },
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


def _find_valid(db: Session, ticket: Ticket, lock: bool = False) -> Order:
    """The link of the buyer, while it has not expired."""
    order = _find(db, ticket, lock)
    if _expired(order):
        raise HTTPException(410, "order_link_expired")
    return order


def _expired(order: Order) -> bool:
    return order.link_expires is not None and order.link_expires <= now()


def _find_own(db: Session, user: User, order_id: str, lock: bool = False) -> Order:
    """An order of the account, by the e-mail that its owner confirmed."""
    if user.email_confirmed_at is None:
        raise HTTPException(403, "email_not_confirmed")
    query = select(Order).where(Order.id == order_id, Order.email == user.email)
    order = db.scalar(query.with_for_update() if lock else query)
    if order is None:
        raise HTTPException(404, "Order not found")
    return order


def _start_link(order: Order) -> None:
    order.link_expires = now() + get_settings().order_link_days * 86400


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
        "link_expires": order.link_expires,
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
    order = Order(
        id=uid(),
        link_turn=1,
        email=email,
        status="held" if held else "waiting",
        recipe=body.recipe.model_dump(mode="json"),
        price_cents=settings.order_price_cents,
    )
    buyer_key, seller_key = _buyer_key(order), _seller_key(order)
    db.add(order)
    db.flush()
    price, called = _money(order.price_cents), _called(order)
    seller_link = _link("liberar", order, seller_key)
    buyer_link = _link("pedido", order, buyer_key)
    _mail(
        db, order, settings.seller_email, "seller-held" if held else "seller-new",
        f"Pedido {order.number}, {price}" + (": espera sua aprovação" if held else ""),
        f"Pedido {order.number} aberto, {called}: {price}, para {order.email}.\n"
        f"Identificador do Pix: {_pix_id(order)}\n\n"
        + (
            "Este e-mail já teve um pedido devolvido. O Pix só aparece para a pessoa "
            "se você aprovar aqui:\n"
            if held
            else "Quando o valor aparecer no extrato do banco, libere o arquivo aqui:\n"
        )
        + seller_link,
        seller_link,
    )
    _mail(
        db, order, order.email, "order-held" if held else "order-new",
        f"Seu {called}, pedido {order.number}",
        f"Este é o endereço do seu pedido {order.number}, de {price}:\n"
        + buyer_link
        + (
            "\n\nAntes do pagamento, vamos conferir o pedido. Avisamos por e-mail quando o Pix "
            "estiver pronto."
            if held
            else "\n\nNele você encontra o Pix, avisa que pagou e, depois da conferência, "
            "baixa o arquivo."
        )
        + "\nSe não foi você que fez este pedido, ignore esta mensagem.",
        buyer_link,
    )
    add(db, {"new:order": 1})
    db.commit()
    order.buyer_key = buyer_key
    return order


def claim_payment(db: Session, ticket: Ticket) -> Order:
    return _claim(db, _find_valid(db, ticket, lock=True))


def claim_own_payment(db: Session, user: User, order_id: str) -> Order:
    return _claim(db, _find_own(db, user, order_id, lock=True))


def _claim(db: Session, order: Order) -> Order:
    """The person says that the Pix was sent. Nothing is delivered because of it."""
    if order.status == "waiting":
        order.status = "checking"
        link = _link("liberar", order, _seller_key(order))
        _mail(
            db, order, get_settings().seller_email, "seller-paid",
            f"Pedido {order.number}: Pix avisado",
            f"{order.email} avisou que pagou {_money(order.price_cents)} "
            f"(identificador {_pix_id(order)}).\n\n"
            "Confira no extrato do banco, não em comprovante, e libere aqui:\n"
            + link,
            link,
        )
    db.commit()
    return order


def release_order(db: Session, ticket: Ticket) -> Order:
    """The seller found the payment. Asking twice does not send the file twice."""
    order = _find(db, ticket, lock=True, seller=True)
    if order.status != "released":
        _require(order, "waiting", "checking")
        order.status, order.released_at = "released", now()
        _start_link(order)
        link = _link("pedido", order, _buyer_key(order))
        _mail(
            db, order, order.email, "order-released", f"Seu céu chegou, pedido {order.number}",
            f"O pagamento foi confirmado. Baixe o arquivo do seu {_called(order)} aqui:\n" + link
            + f"\n\nO link vale por {get_settings().order_link_days} dias. Se ele vencer, a própria "
            "página manda outro para este e-mail.\n"
            "Com uma conta no Arcana neste mesmo e-mail, o arquivo também fica guardado nela.",
            link,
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
        link = _link("pedido", order, _buyer_key(order))
        _mail(
            db, order, order.email, "order-approved", f"Pedido {order.number}: o Pix está pronto",
            f"Conferimos o seu pedido. O Pix de {_money(order.price_cents)} está aqui:\n" + link,
            link,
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
            db, order, order.email, "order-refunded", f"Pedido {order.number}: valor devolvido",
            f"Devolvemos {_money(order.price_cents)} para a conta que fez o Pix. "
            "O arquivo deste pedido não está mais disponível.",
        )
    db.commit()
    return order


def renew_link(db: Session, ticket: Ticket) -> None:
    """A new link goes to the e-mail of the order, never to whoever asked for it."""
    order = _find(db, ticket, lock=True)
    _require(order, "released")
    if not _expired(order):
        raise HTTPException(409, "order_link_valid")
    order.link_turn += 1
    _start_link(order)
    link = _link("pedido", order, _buyer_key(order))
    _mail(
        db, order, order.email, "order-link", f"Novo link do pedido {order.number}",
        f"Aqui está o novo link do seu {_called(order)}:\n" + link
        + f"\n\nEle vale por {get_settings().order_link_days} dias.",
        link,
    )
    db.commit()


def open_order(db: Session, ticket: Ticket) -> Order:
    return _find_valid(db, ticket)


def open_own(db: Session, user: User, order_id: str) -> Order:
    return _find_own(db, user, order_id)


def own_orders(db: Session, user: User) -> dict:
    """What was bought with the e-mail of the account, once its owner confirmed it."""
    confirmed = user.email_confirmed_at is not None
    query = select(Order).where(Order.email == user.email).order_by(Order.number.desc())
    return {
        "email_confirmed": confirmed,
        "orders": [
            {"id": o.id, "number": o.number, "status": o.status, "recipe": o.recipe,
             "created_at": o.created_at}
            for o in (db.scalars(query) if confirmed else ())
        ],
    }


def order_file(db: Session, ticket: Ticket, file: str) -> bytes:
    return _draw(db, _find_valid(db, ticket), file)


def own_file(db: Session, user: User, order_id: str, file: str) -> bytes:
    return _draw(db, _find_own(db, user, order_id), file)


def _draw(db: Session, order: Order, file: str) -> bytes:
    """The clean picture leaves the server only after the payment was confirmed."""
    if order.status != "released":
        raise HTTPException(409, "order_not_released")
    recipe = RECIPE.validate_python(order.recipe)
    # The drawing takes a while: the connection goes back before it starts.
    db.close()
    return draw_print(recipe, FILES[file])


def review_order(db: Session, ticket: Ticket) -> Order:
    return _find(db, ticket, seller=True)


def forget_abandoned(db: Session) -> None:
    """Orders that nobody said to have paid do not keep the e-mail of a person forever."""
    limit = now() - get_settings().order_abandoned_days * 86400
    db.execute(delete(Order).where(Order.status.in_(("held", "waiting")), Order.created_at < limit))
    db.commit()
