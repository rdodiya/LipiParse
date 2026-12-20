"""`GET /me/settings` and `PUT /me/settings {keep_history: bool}` (frontend settings page). Per user, per tenant.
Answer: `{keep_history, delete_after?, drive_connected?, drive_reconnect_needed?}`; the Drive keys only when Drive is
on (core/drive.py)."""
import json

from fastapi import APIRouter, Depends, Request

from .drive import drive_settings
from .history import set_keep_history, settings_of
from .identity import Caller
from .jobs import ApiError, caller, store_of
from .store import Store

router = APIRouter()


@router.get("/me/settings")
def get_settings(request: Request, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    return {**settings_of(store, who.client_id, who.user_id), **drive_settings(request, who)}


@router.put("/me/settings")
async def put_settings(request: Request, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    try:
        body = json.loads(await request.body())
    except ValueError:
        body = None
    if not (isinstance(body, dict) and body.keys() == {"keep_history"} and isinstance(body["keep_history"], bool)):
        raise ApiError(422, "invalid_request", "Send {\"keep_history\": true} or {\"keep_history\": false}.")
    return {**set_keep_history(store, who.client_id, who.user_id, body["keep_history"], request.app.state.clock()),
            **drive_settings(request, who)}
