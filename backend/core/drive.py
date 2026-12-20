"""Google Drive (PRD 10.1, Task 12): connect with OAuth (authorization code + PKCE), keep the refresh token encrypted,
disconnect. The upload itself runs in the worker (`core/drive_worker.py`).

Flow: `POST /me/drive/connect` -> `{authorize_url}`; the browser goes there; Google sends it back to
`DRIVE_REDIRECT_URI?code=...&state=...`; the page there sends `POST /me/drive/callback {code, state}` with the
caller's bearer token. The state is a random single-use value stored server-side with the caller's tenant and user, the
PKCE verifier and a 10-minute expiry, so a forged, expired, replayed or another user's state is `400 invalid_state`.
Tokens, codes, the verifier and the client secret are never logged, returned or put in error messages: `DriveError`
carries a short code only (`invalid_grant`, `google_500`, ...).
"""
import base64
import hashlib
import json
import logging
import re
import secrets
import uuid
from datetime import datetime, timedelta
from typing import Protocol
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, MultiFernet
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr

from .config import Config
from .identity import Caller
from .jobs import ApiError, caller, owned_job, public_job, store_of
from .store import Store

SCOPE = "https://www.googleapis.com/auth/drive.file"  # only files this app creates; never widen it
FOLDER = "LipiParse"
STATE_TTL = timedelta(minutes=10)
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
FILES_URL = "https://www.googleapis.com/drive/v3/files"
UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3/files"
FOLDER_MIME = "application/vnd.google-apps.folder"

log = logging.getLogger("core.drive")


class DriveError(Exception):
    """A Drive or OAuth call failed. `str(e)` is a short code, never a token. `dead`: the connection no longer works
    (invalid_grant, 401): the user must connect again, retrying will not help."""

    def __init__(self, code: str, dead: bool = False):
        super().__init__(code)
        self.dead = dead


class DriveClient(Protocol):
    def exchange(self, code: str, verifier: str) -> str: ...  # -> refresh token
    def refresh(self, refresh_token: str) -> str: ...  # -> access token
    def upload(self, access_token: str, folder_name: str, filename: str, data: bytes, mime: str) -> str: ...  # -> file id
    def revoke(self, token: str) -> None: ...


def google_error(r: httpx.Response) -> str:
    """Google's short error code (`invalid_grant`) when it sent one, else `google_<status>`. Never the body itself."""
    try:
        code = r.json().get("error")
    except (ValueError, AttributeError):
        code = None
    return code if isinstance(code, str) and re.fullmatch(r"[a-z_]{1,40}", code) else f"google_{r.status_code}"


class HttpDriveClient:
    """Google's OAuth and Drive v3 endpoints over httpx. Never used in tests (they set `app.state.drive_client`)."""

    def __init__(self, client_id: str, client_secret: str, redirect_uri: str, timeout: float = 30.0):
        self.client_id, self.client_secret, self.redirect_uri, self.timeout = client_id, client_secret, redirect_uri, timeout

    def _call(self, method: str, url: str, **kw) -> httpx.Response:
        try:
            r = httpx.request(method, url, timeout=self.timeout, **kw)
        except httpx.HTTPError as e:
            raise DriveError(f"network_{type(e).__name__}") from None
        if r.status_code >= 300:
            code = google_error(r)
            raise DriveError(code, dead=r.status_code == 401 or code in ("invalid_grant", "invalid_client", "unauthorized_client"))
        return r

    def _token(self, form: dict) -> dict:
        r = self._call("POST", TOKEN_URL, data={**form, "client_id": self.client_id, "client_secret": self.client_secret})
        try:
            return r.json()
        except ValueError:
            raise DriveError("google_unreadable") from None

    def exchange(self, code: str, verifier: str) -> str:
        body = self._token({"grant_type": "authorization_code", "code": code, "code_verifier": verifier,
                            "redirect_uri": self.redirect_uri})
        if not isinstance(body.get("refresh_token"), str):  # prompt=consent should always give one
            raise DriveError("no_refresh_token")
        return body["refresh_token"]

    def refresh(self, refresh_token: str) -> str:
        body = self._token({"grant_type": "refresh_token", "refresh_token": refresh_token})
        if not isinstance(body.get("access_token"), str):
            raise DriveError("no_access_token")
        return body["access_token"]

    def revoke(self, token: str) -> None:
        self._call("POST", REVOKE_URL, data={"token": token})

    def _folder(self, auth: dict, name: str) -> str:
        """The app's folder, created when missing. With drive.file only folders this app created are visible."""
        quoted = name.replace("\\", "\\\\").replace("'", "\\'")
        found = self._call("GET", FILES_URL, headers=auth, params={
            "q": f"name = '{quoted}' and mimeType = '{FOLDER_MIME}' and trashed = false", "fields": "files(id)", "spaces": "drive"})
        files = found.json().get("files") or []
        if files:
            return files[0]["id"]
        return self._call("POST", FILES_URL, headers=auth, params={"fields": "id"},
                          json={"name": name, "mimeType": FOLDER_MIME}).json()["id"]

    def upload(self, access_token: str, folder_name: str, filename: str, data: bytes, mime: str) -> str:
        auth = {"Authorization": f"Bearer {access_token}"}
        meta = json.dumps({"name": filename, "parents": [self._folder(auth, folder_name)]})
        b = uuid.uuid4().hex
        body = (f"--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{meta}\r\n"
                f"--{b}\r\nContent-Type: {mime}\r\n\r\n").encode() + data + f"\r\n--{b}--\r\n".encode()
        r = self._call("POST", UPLOAD_URL, params={"uploadType": "multipart", "fields": "id"}, content=body,
                       headers={**auth, "Content-Type": f"multipart/related; boundary={b}"})
        return r.json()["id"]


def keys(config: Config) -> MultiFernet:
    """DRIVE_TOKEN_KEY: one Fernet key, or several comma separated (rotation): the first encrypts, any decrypts."""
    return MultiFernet([Fernet(k.strip()) for k in config.drive_token_key.split(",")])


def challenge(verifier: str) -> str:
    """PKCE S256."""
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def authorize_url(config: Config, state: str, code_challenge: str) -> str:
    return AUTH_URL + "?" + urlencode({
        "client_id": config.drive_client_id, "redirect_uri": config.drive_redirect_uri, "response_type": "code",
        "scope": SCOPE, "access_type": "offline", "prompt": "consent", "state": state,
        "code_challenge": code_challenge, "code_challenge_method": "S256"})


def drive_settings(request: Request, who: Caller) -> dict:
    """The Drive part of `GET /me/settings`: `drive_connected`, plus `drive_reconnect_needed` when the stored
    connection stopped working (revoked, expired, or unreadable with the current key). Nothing when Drive is off."""
    if not request.app.state.config.drive_enabled:
        return {}
    token = request.app.state.store.get_drive_token(who.client_id, who.user_id)
    out = {"drive_connected": bool(token and not token.needs_reconnect)}
    if token and token.needs_reconnect:
        out["drive_reconnect_needed"] = True
    return out


def require_drive(request: Request) -> None:
    if not request.app.state.config.drive_enabled:
        raise ApiError(404, "not_available", "Google Drive is not available on this service.")


router = APIRouter(dependencies=[Depends(require_drive)])


class CallbackBody(BaseModel):
    code: StrictStr = Field(min_length=1, max_length=2048)
    state: StrictStr


class DisconnectBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    delete_server_copies: StrictBool = False


@router.post("/me/drive/connect")
def connect(request: Request, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    state, verifier, now = secrets.token_urlsafe(32), secrets.token_urlsafe(48), request.app.state.clock()
    store.add_drive_state(state, who.client_id, who.user_id, verifier, (now + STATE_TTL).isoformat(), now.isoformat())
    return {"authorize_url": authorize_url(request.app.state.config, state, challenge(verifier))}


@router.post("/me/drive/callback")
def callback(request: Request, body: CallbackBody, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    now = request.app.state.clock()
    row = store.take_drive_state(body.state, who.client_id, who.user_id) if 0 < len(body.state) <= 128 else None
    if row is None or datetime.fromisoformat(row["expires_at"]) < now:
        raise ApiError(400, "invalid_state", "This Google Drive connection request has expired or was already used. Connect again.")
    try:
        refresh_token = request.app.state.drive_client.exchange(body.code, row["verifier"])
    except DriveError as e:
        log.warning("drive connect failed: %s", e)
        raise ApiError(502, "drive_error", "Google Drive could not be connected.", retryable=not e.dead)
    store.put_drive_token(who.client_id, who.user_id, request.app.state.drive_keys.encrypt(refresh_token.encode()), now.isoformat())
    log.info("drive connected for a user of %s", who.client_id)
    return {"drive_connected": True}


@router.delete("/me/drive")
@router.post("/me/drive/disconnect")
def disconnect(request: Request, body: DisconnectBody | None = None, who: Caller = Depends(caller),
               store: Store = Depends(store_of)):
    """Delete the stored token, then revoke it at Google (best effort). Files already in Drive stay (they are the
    user's). With `{delete_server_copies: true}` the caller's own jobs (not running ones) are deleted too, audited."""
    token = store.get_drive_token(who.client_id, who.user_id)
    store.delete_drive_token(who.client_id, who.user_id)
    if token:
        try:
            request.app.state.drive_client.revoke(request.app.state.drive_keys.decrypt(token.ciphertext).decode())
        except Exception as e:  # the token is gone here either way; Google forgets it when it expires
            log.warning("drive revoke failed: %s", e if isinstance(e, DriveError) else type(e).__name__)
    deleted = 0
    if body and body.delete_server_copies:
        now = request.app.state.clock().isoformat()
        for job in store.list_user_jobs(who.client_id, who.user_id):
            if job.status != "running" and store.delete_job(who.client_id, job.id):
                store.add_audit(who.client_id, job.id, "user_delete", "drive_disconnect", now)
                deleted += 1
    return {"drive_connected": False, "deleted_jobs": deleted}


@router.post("/jobs/{job_id}/drive/retry")
def retry(job_id: str, who: Caller = Depends(caller), store: Store = Depends(store_of)):
    """Queue a done job's Drive save again (after a failure, or one finished before connecting). Only the job's owner:
    their own token is the one used."""
    job = owned_job(job_id, who, store)
    if job.user_id != who.user_id:
        raise ApiError(404, "not_found", "No such job.")
    if job.status != "done":
        raise ApiError(409, "not_ready", "The job has not finished.", retryable=True)
    token = store.get_drive_token(who.client_id, who.user_id)
    if not token or token.needs_reconnect:
        raise ApiError(409, "drive_not_connected", "Connect Google Drive in Settings first.")
    store.queue_drive_upload(who.client_id, job_id)
    return public_job(store.get_job(who.client_id, job_id))
