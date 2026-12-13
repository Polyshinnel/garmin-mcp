"""Secret-path authentication for the Streamable HTTP transport."""

import re
import secrets
from collections.abc import Awaitable, Callable
from typing import Any

from starlette.responses import PlainTextResponse

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43,}\Z")


def validate_token(token: str | None) -> str:
    # Length/format cannot establish entropy. Generate using token_urlsafe(32).
    if token is None or not TOKEN_PATTERN.fullmatch(token):
        raise ValueError(
            "MCP_ACCESS_TOKEN must be a URL-safe secret of at least 43 characters; "
            "generate it with secrets.token_urlsafe(32)."
        )
    return token


class SecretPath:
    def __init__(self, app: Callable[..., Awaitable[Any]], token: str):
        self.app = app
        self._token = validate_token(token).encode("ascii")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        prefix = "/mcp/"
        candidate = path[len(prefix) :] if path.startswith(prefix) else ""
        try:
            candidate_bytes = candidate.encode("ascii")
        except UnicodeEncodeError:
            candidate_bytes = b""
        if not secrets.compare_digest(candidate_bytes, self._token):
            await PlainTextResponse("Not Found", status_code=404)(scope, receive, send)
            return
        # Never pass the secret path to the MCP app or its diagnostic logs.
        scope = dict(scope, path="/mcp", raw_path=b"/mcp")
        await self.app(scope, receive, send)
