import logging
import sys

import pytest
from mcp.server.mcpserver import MCPServer
from starlette.testclient import TestClient

from garmin_personal_mcp import cli
from garmin_personal_mcp.http_auth import SecretPath, validate_token

TOKEN = "a" * 43  # Test fixture only; real secrets must be random.
HEADERS = {"accept": "application/json, text/event-stream", "host": "localhost"}
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-11-25",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    },
}


def app():
    server = MCPServer("test")
    return SecretPath(
        server.streamable_http_app(transport_security=cli.transport_security([])), TOKEN
    )


@pytest.mark.parametrize(
    "method", ["GET", "POST", "DELETE", "PUT", "PATCH", "OPTIONS", "HEAD"]
)
@pytest.mark.parametrize(
    "path", ["/mcp", "/mcp/", "/mcp/incorrect", "/mcp/incorrect/extra"]
)
@pytest.mark.parametrize("session", [None, "invented-session-id"])
def test_denies_all_methods_before_session_handling(method, path, session):
    headers = dict(HEADERS)
    if session:
        headers["mcp-session-id"] = session
    with TestClient(app()) as client:
        assert client.request(method, path, headers=headers).status_code == 404


def test_streamable_http_initialization_and_session_protected(caplog):
    with caplog.at_level(logging.DEBUG), TestClient(app()) as client:
        response = client.post(f"/mcp/{TOKEN}", headers=HEADERS, json=INITIALIZE)
        assert response.status_code == 200
        session = response.headers["mcp-session-id"]
        headers = {**HEADERS, "mcp-session-id": session}
        assert client.delete("/mcp/wrong", headers=headers).status_code == 404
        assert client.delete("/mcp", headers=headers).status_code == 404
        assert client.delete(f"/mcp/{TOKEN}", headers=headers).status_code == 200
    # TestClient's own httpx2 logger is client-side, outside the server.
    assert all(
        TOKEN not in record.getMessage()
        for record in caplog.records
        if record.name != "httpx2"
    )


def test_http_requires_secret_before_server_start(monkeypatch, capsys):
    monkeypatch.delenv("MCP_ACCESS_TOKEN", raising=False)
    monkeypatch.setattr(sys, "argv", ["garmin-personal-mcp", "--http"])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code != 0
    assert "MCP_ACCESS_TOKEN" in capsys.readouterr().err


@pytest.mark.parametrize(
    "value", [None, "", "short", "a" * 42, "a" * 42 + "/", "🔥" * 43]
)
def test_rejects_missing_or_invalid_secret(value):
    with pytest.raises(ValueError):
        validate_token(value)


def test_http_disables_access_logs(monkeypatch):
    import uvicorn

    captured = {}
    monkeypatch.setenv("MCP_ACCESS_TOKEN", TOKEN)
    monkeypatch.setattr(sys, "argv", ["garmin-personal-mcp", "--http"])
    monkeypatch.setattr(uvicorn, "run", lambda *a, **kw: captured.update(kw))
    cli.main()
    assert captured["access_log"] is False
