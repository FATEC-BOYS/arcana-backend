from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import check_bucket, client_ip
from app.core.tally import note
from app.db.session import get_session
from app.modules.sky.schemas import Natal, Recipe
from app.modules.sky.service import PressFailure, draw_preview

router = APIRouter()


@router.post(
    "/preview", response_class=Response, responses={200: {"content": {"image/webp": {}}}}
)
def preview(recipe: Recipe, request: Request, db: Session = Depends(get_session)):
    check_bucket(db, "sky:preview", client_ip(request), get_settings().preview_attempt_limit)
    try:
        picture = draw_preview(recipe)
    except PressFailure as failure:
        note(db, f"press:{failure}")
        raise HTTPException(503, "press_unavailable") from None
    note(db, "preview:natal" if isinstance(recipe, Natal) else "preview:sky")
    return Response(picture, media_type="image/webp")
