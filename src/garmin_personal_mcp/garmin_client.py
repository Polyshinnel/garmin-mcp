import os
import stat
from collections.abc import Callable
from pathlib import Path

import requests
from garmin_personal_api import (
    GarminPersonalApiClient,
    GarminPersonalApiError,
    HttpError,
    PersonalApiAuthenticator,
    resolve_api_key,
)

KEY_PAGE = "https://connect.garmin.com/app/settings/personalApiToken"
RECONNECT_HINT = (
    f"Create a key at {KEY_PAGE} and run `garmin-personal-mcp auth` "
    "(or set GARMIN_PERSONAL_API_KEY)."
)
UNREACHABLE_HINT = "Check your internet connection or proxy, then try again."
UNAUTHORIZED = 401
KEY_REJECTED_STATUSES = {400, 401, 403}
OFFICIAL_URL = "https://personal.connectapi.garmin.com"


class GarminSession(requests.Session):
    def __init__(self):
        super().__init__()
        self.trust_env = False

    def request(self, method, url, **kwargs):
        if not url.startswith(OFFICIAL_URL + "/"):
            raise ApiKeyError("Unapproved Garmin API address.")
        kwargs["allow_redirects"] = False
        response = super().request(method, url, **kwargs)
        if 300 <= response.status_code < 400:
            response.close()
            raise GarminPersonalApiError("Garmin redirect refused.")
        return response


def check_config() -> None:
    if os.environ.get("GARMIN_PERSONAL_API_BASE_URL", OFFICIAL_URL) != OFFICIAL_URL:
        raise ApiKeyError("Unapproved Garmin API address.")
    directory = Path.home() / ".config" / "garmin"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = directory.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise ApiKeyError(
            "Garmin configuration directory must be private and owner controlled."
        )
    for name in ("connect-personal-api-key", "connect-personal-api-bearer-token.json"):
        path = directory / name
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
        ):
            raise ApiKeyError("Garmin secret files must be private regular files.")


class ApiKeyError(RuntimeError):
    pass


def bearer_token(
    authenticator: PersonalApiAuthenticator,
    api_key: str | None,
    *,
    force_refresh: bool,
) -> str:
    try:
        key = resolve_api_key(api_key)
    except GarminPersonalApiError as exc:
        raise ApiKeyError(
            f"No usable Garmin Personal API key was found. {RECONNECT_HINT}"
        ) from exc
    try:
        token = authenticator.obtain_token(key, force_refresh=force_refresh)
    except HttpError as exc:
        if exc.status_code not in KEY_REJECTED_STATUSES:
            raise
        raise ApiKeyError(
            f"Garmin rejected the Personal API key (HTTP {exc.status_code}); it "
            f"may have expired or been deleted. {RECONNECT_HINT}"
        ) from exc
    except GarminPersonalApiError:
        raise ApiKeyError(f"Garmin authentication failed. {RECONNECT_HINT}") from None
    return token.access_token


def run[T](op: Callable[[GarminPersonalApiClient], T], access_token: str) -> T:
    with GarminPersonalApiClient(access_token, session=GarminSession()) as client:
        return op(client)


def call[T](
    op: Callable[[GarminPersonalApiClient], T], *, api_key: str | None = None
) -> T:
    """Bearer tokens can be revoked before their exp claim, so a 401 gets one
    retry with a freshly exchanged token."""
    check_config()
    key_path = os.environ.get("GARMIN_PERSONAL_API_KEY_FILE")
    if api_key is None and key_path:
        path = Path(key_path)
        info = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
        ):
            raise ApiKeyError(
                "Garmin secret file must be a private, owner-controlled regular file."
            )
        api_key = path.read_text(encoding="utf-8").strip()
    with PersonalApiAuthenticator(session=GarminSession()) as authenticator:
        try:
            return run(op, bearer_token(authenticator, api_key, force_refresh=False))
        except HttpError as exc:
            if exc.status_code != UNAUTHORIZED:
                raise
        return run(op, bearer_token(authenticator, api_key, force_refresh=True))
