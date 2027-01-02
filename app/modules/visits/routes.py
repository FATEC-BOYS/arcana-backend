from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import check_bucket, client_ip
from app.core.tally import note
from app.db.session import get_session

router = APIRouter()


@router.post("", status_code=204)
def visit(request: Request, db: Session = Depends(get_session)):
    """One more visit today. The browser calls it once a day, and says nothing about the person."""
    check_bucket(db, "visit", client_ip(request), get_settings().visit_attempt_limit)
    note(db, "visit")
    return Response(status_code=204)
