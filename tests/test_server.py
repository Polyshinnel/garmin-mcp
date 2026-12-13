import asyncio
import datetime
import json

import pytest
from conftest import FakeClient

from garmin_personal_mcp import garmin_client, server


@pytest.fixture
def client(monkeypatch):
    fake = FakeClient({"search/activities": [], "dailySleep": {"sleepTimeSeconds": 1}})
    monkeypatch.setattr(garmin_client, "call", lambda op: op(fake))
    return fake


def tools():
    return asyncio.run(server.mcp.list_tools())


def test_parse_day_explains_the_expected_format():
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        server.parse_day("10/20/2026")


def test_parse_range_defaults_to_the_week_ending_today():
    first, last = server.parse_range(None, "2026-10-21")
    assert (first, last) == (datetime.date(2026, 10, 15), datetime.date(2026, 10, 21))


def test_parse_range_rejects_an_inverted_range():
    with pytest.raises(ValueError, match="swap"):
        server.parse_range("2026-10-22", "2026-10-21")


def test_parse_range_explains_a_future_start_without_an_end():
    tomorrow = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    with pytest.raises(ValueError, match="which end defaults to") as error:
        server.parse_range(tomorrow, None)
    assert "swap" not in str(error.value)


def test_every_endpoint_has_a_tool():
    assert len(tools()) == 25


def test_tools_are_read_only_except_the_local_download():
    writers = [tool.name for tool in tools() if not tool.annotations.read_only_hint]
    assert writers == []


def test_every_tool_is_described():
    assert all(tool.description and tool.title for tool in tools())


def test_no_data_is_explained(client):
    result = asyncio.run(server.garmin_get_hrv("2026-10-20"))
    assert result == server.NO_DATA


def test_tool_returns_garmin_data(client):
    assert asyncio.run(server.garmin_get_sleep("2026-10-20")) == {"sleepTimeSeconds": 1}


def test_list_results_are_wrapped_so_empty_ones_still_render(client):
    result = asyncio.run(server.mcp.call_tool("garmin_search_activities", {}))
    [content] = result.content
    assert json.loads(content.text) == {"results": []}


def test_search_without_dates_lists_the_most_recent(client):
    asyncio.run(server.garmin_search_activities(limit=5))
    [(path, params)] = client.calls
    assert "startDate" not in params
    assert params["limit"] == 5


def test_search_with_only_an_end_date_uses_the_week_before_it(client):
    asyncio.run(server.garmin_search_activities(end="2026-10-21", favorite=True))
    [(path, params)] = client.calls
    assert params["startDate"] == "2026-10-15"
    assert params["favorite"] == 1
