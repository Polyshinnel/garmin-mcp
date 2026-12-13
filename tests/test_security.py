import asyncio
import os
from pathlib import Path

import pytest
import requests
from garmin_personal_api import GarminPersonalApiError, HttpError

from garmin_personal_mcp import garmin_client, server


def test_tools_are_read_only_and_no_download():
    tools = asyncio.run(server.mcp.list_tools())
    assert all(tool.annotations.read_only_hint for tool in tools)
    assert "garmin_download_activity" not in {tool.name for tool in tools}
    search = next(tool for tool in tools if tool.name == "garmin_search_activities")
    assert not {"north", "south", "east", "west"} & set(
        search.input_schema["properties"]
    )


def test_only_known_metric_fields_are_returned_at_any_depth():
    result = server.safe_metrics(
        {
            "activities": [
                {
                    "distance": 42,
                    "latitude": 1,
                    "route": {"distance": 99},
                    "unknown": {"longitude": 2},
                }
            ],
            "dailySleepDTO": {"sleepTimeSeconds": 100, "position": [1, 2]},
        }
    )
    assert result == {
        "activities": [{"distance": 42}],
        "dailySleepDTO": {"sleepTimeSeconds": 100},
    }


def test_error_does_not_expose_upstream_response():
    error = HttpError(
        status_code=500,
        method="GET",
        url="https://example.test/secret",
        response_text="secret-token and health data",
    )
    assert (
        server.garmin_error_message(error)
        == "Garmin's servers had a problem; try again later."
    )


def test_base_url_override_rejected(monkeypatch):
    monkeypatch.setenv("GARMIN_PERSONAL_API_BASE_URL", "https://evil.example")
    with pytest.raises(garmin_client.ApiKeyError):
        garmin_client.check_config()


def test_redirect_rejected_without_following(monkeypatch):
    seen = {}

    def request(self, method, url, **kwargs):
        seen.update(kwargs)
        response = requests.Response()
        response.status_code = 302
        response._content = b""
        response._content_consumed = True
        response.headers["Location"] = "https://evil.example"
        return response

    monkeypatch.setattr(requests.Session, "request", request)
    session = garmin_client.GarminSession()
    assert session.trust_env is False
    with pytest.raises(GarminPersonalApiError, match="redirect refused"):
        session.get(garmin_client.OFFICIAL_URL + "/path")
    assert seen["allow_redirects"] is False


def test_secret_file_permissions_checked(isolated_home):
    directory = Path(isolated_home) / ".config" / "garmin"
    directory.mkdir(mode=0o700, parents=True)
    token = directory / "connect-personal-api-bearer-token.json"
    token.write_text("fake")
    os.chmod(token, 0o644)
    with pytest.raises(garmin_client.ApiKeyError):
        garmin_client.check_config()
