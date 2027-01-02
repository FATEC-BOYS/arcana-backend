from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.captcha import verify_captcha
from app.core.config import get_settings
from app.core.security import check_bucket, client_ip, require_user
from app.core.tally import note
from app.db.models import User
from app.db.session import get_session
from app.modules.orders.schemas import (
    CreatedOut,
    FileTicket,
    NewOrder,
    OfferOut,
    OrderOut,
    OwnOrdersOut,
    ReviewOut,
    Ticket,
    Wanted,
)
from app.modules.orders.service import (
    approve_order,
    claim_own_payment,
    claim_payment,
    create_order,
    offer_view,
    open_order,
    open_own,
    order_file,
    order_view,
    own_file,
    own_orders,
    refund_order,
    release_order,
    renew_link,
    review_order,
    review_view,
)
from app.modules.sky.service import FILES, PressFailure

router = APIRouter()


def visits(request: Request, db: Session = Depends(get_session)):
    check_bucket(db, "order:visit", client_ip(request), get_settings().auth_session_attempt_limit)


@router.get("/offer", response_model=OfferOut)
def offer():
    return offer_view()


@router.post("", status_code=201, response_model=CreatedOut)
def create(body: NewOrder, request: Request, db: Session = Depends(get_session)):
    settings = get_settings()
    if not settings.sales_open:
        raise HTTPException(503, "sales_closed")
    check_bucket(db, "order:peer", client_ip(request), settings.auth_attempt_limit)
    verify_captcha(body.captcha_token, "order")
    # After the challenge, so that nobody fills the mailbox of someone else.
    check_bucket(db, "order:email", str(body.email).lower(), settings.auth_account_attempt_limit)
    order = create_order(db, body)
    return {**order_view(order), "key": order.buyer_key}


@router.post("/open", response_model=OrderOut, dependencies=[Depends(visits)])
def opened(ticket: Ticket, db: Session = Depends(get_session)):
    return order_view(open_order(db, ticket))


@router.post("/paid", response_model=OrderOut, dependencies=[Depends(visits)])
def paid(ticket: Ticket, db: Session = Depends(get_session)):
    return order_view(claim_payment(db, ticket))


PICTURES = {200: {"content": {f.media_type: {} for f in FILES.values()}}}


def drawn(db: Session, file: str, draw) -> Response:
    try:
        picture = draw()
    except PressFailure as failure:
        note(db, f"press:{failure}")
        raise HTTPException(503, "press_unavailable") from None
    note(db, f"file:{file}")
    return Response(picture, media_type=FILES[file].media_type)


@router.post(
    "/file", dependencies=[Depends(visits)], response_class=Response, responses=PICTURES
)
def file(ticket: FileTicket, db: Session = Depends(get_session)):
    return drawn(db, ticket.file, lambda: order_file(db, ticket, ticket.file))


@router.post("/renew", status_code=202, dependencies=[Depends(visits)])
def renew(ticket: Ticket, db: Session = Depends(get_session)):
    renew_link(db, ticket)
    return {"detail": "Sent"}


@router.get("/mine", response_model=OwnOrdersOut)
def mine(user: User = Depends(require_user), db: Session = Depends(get_session)):
    return own_orders(db, user)


@router.get("/mine/{order_id}", response_model=OrderOut)
def own(order_id: str, user: User = Depends(require_user), db: Session = Depends(get_session)):
    return order_view(open_own(db, user, order_id))


@router.post("/mine/{order_id}/paid", response_model=OrderOut)
def own_paid(
    order_id: str, user: User = Depends(require_user), db: Session = Depends(get_session)
):
    return order_view(claim_own_payment(db, user, order_id))


@router.post(
    "/mine/{order_id}/file", dependencies=[Depends(visits)], response_class=Response,
    responses=PICTURES,
)
def own_print(
    order_id: str, body: Wanted,
    user: User = Depends(require_user), db: Session = Depends(get_session),
):
    return drawn(db, body.file, lambda: own_file(db, user, order_id, body.file))


@router.post("/review", response_model=ReviewOut, dependencies=[Depends(visits)])
def review(ticket: Ticket, db: Session = Depends(get_session)):
    return review_view(review_order(db, ticket))


@router.post("/release", response_model=ReviewOut, dependencies=[Depends(visits)])
def release(ticket: Ticket, db: Session = Depends(get_session)):
    return review_view(release_order(db, ticket))


@router.post("/approve", response_model=ReviewOut, dependencies=[Depends(visits)])
def approve(ticket: Ticket, db: Session = Depends(get_session)):
    return review_view(approve_order(db, ticket))


@router.post("/refund", response_model=ReviewOut, dependencies=[Depends(visits)])
def refund(ticket: Ticket, db: Session = Depends(get_session)):
    return review_view(refund_order(db, ticket))
