import json
from unittest.mock import Mock

import pytest
import requests
from txtai.pipeline import Pipeline

from desearch_txtai import Desearch, DesearchClient, DesearchError, DesearchTool, desearch_search
from desearch_txtai.pipeline import normalize


@pytest.fixture
def http(monkeypatch):
    response = Mock(status_code=200)
    response.json.return_value = {"data": [
        {"title": "Example", "link": "https://example.org", "snippet": "Details"},
        {"title": "Second", "url": "https://example.org/2"},
    ]}
    request = Mock(return_value=response)
    monkeypatch.setattr(requests, "request", request)
    monkeypatch.setenv("DESEARCH_API_KEY", "test-secret")
    return request, response


@pytest.mark.parametrize("mode,method,path,payload", [
    ("search", "POST", "/search", {"query": "hello", "count": 10}),
    ("web", "GET", "/web", {"query": "hello", "start": 0}),
    ("ai", "POST", "/desearch/ai/search", {
        "prompt": "hello", "tools": DesearchClient.TOOLS, "count": 1,
        "streaming": False, "result_type": "LINKS_WITH_SUMMARIES",
    }),
    ("links", "POST", "/desearch/ai/search/links/web", {
        "prompt": "hello", "tools": ["web"], "count": 1,
    }),
    ("x", "GET", "/twitter", {"query": "hello", "count": 1, "sort": "Top"}),
])
def test_modes(http, mode, method, path, payload):
    request, _ = http
    pipeline = Desearch(timeout=7)
    assert isinstance(pipeline, Pipeline)
    assert pipeline("hello", mode, 1) == [
        {"title": "Example", "url": "https://example.org", "snippet": "Details"}
    ]
    request.assert_called_once_with(
        method, "https://api.desearch.ai" + path,
        headers={"Authorization": "Bearer test-secret"}, timeout=7,
        allow_redirects=False, **{"params" if method == "GET" else "json": payload},
    )


@pytest.mark.parametrize("limit,count", [(1, 10), (10, 10), (11, 15), (15, 15), (16, 20), (20, 20), (21, 20)])
def test_search_limits_and_highlights(http, limit, count):
    request, response = http
    response.json.return_value = {"results": [
        {"title": "Page", "url": "https://example.org", "highlights": ["First.", "Second."]}
    ] * count}
    results = Desearch()("hello", mode="search", limit=limit)
    assert request.call_args.kwargs["json"] == {"query": "hello", "count": count}
    assert len(results) == min(limit, count)
    assert results[0] == {"title": "Page", "url": "https://example.org", "snippet": "First. Second."}


@pytest.mark.parametrize("mode", ["ai", "links"])
def test_legacy_snippets(http, mode):
    http[1].json.return_value = {"results": [
        {"title": "Page", "highlights": ["Passage"]},
        {"title": "Second", "summary": "Summary", "highlights": ["Passage"]},
    ]}
    results = Desearch()("hello", mode=mode)
    assert [result["snippet"] for result in results] == ["", "Summary"]


def test_search_batch(http):
    request, response = http
    response.json.side_effect = [
        {"results": [{"title": "Page", "highlights": None}]},
        {"results": []},
    ]
    assert Desearch()(["one", "two"], mode="search") == [
        [{"title": "Page", "url": "", "snippet": ""}], []
    ]
    assert [call.kwargs["json"]["query"] for call in request.call_args_list] == ["one", "two"]


def test_search_client(http):
    request, response = http
    client = DesearchClient()
    assert client.search("hello", count=15) == response.json.return_value
    assert request.call_args.kwargs["json"] == {"query": "hello", "count": 15}
    with pytest.raises(ValueError, match="count"):
        client.search("hello", count=12)
    assert request.call_count == 1


def test_batches(http):
    pipeline = Desearch()
    assert len(pipeline(["one", "two"])) == 2
    assert pipeline([]) == []
    assert http[0].call_count == 2


@pytest.mark.parametrize("key", ["data", "search_results", "results", "organic_results", "tweets"])
def test_envelopes(key):
    assert normalize({key: [{"link": "https://example.org", "text": "Post"}]}) == [
        {"title": "", "url": "https://example.org", "snippet": "Post"}
    ]
    assert normalize({"data": {key: [{"title": "Nested"}]}})[0]["title"] == "Nested"


@pytest.mark.parametrize("value", [None, "answer", {}, {"data": None}, [None, 4, {}]])
def test_empty_and_malformed_results(value):
    assert normalize(value) == []


def test_fallback_envelope():
    assert normalize({"data": [], "results": [{"title": "Fallback"}]})[0]["title"] == "Fallback"


def test_client_options(http):
    client = DesearchClient("explicit", timeout=9)
    client.web("query", start=20)
    assert http[0].call_args.kwargs["params"]["start"] == 20
    assert http[0].call_args.kwargs["headers"]["Authorization"] == "Bearer explicit"
    client.ai("query", result_type="LINKS_ONLY")
    assert http[0].call_args.kwargs["json"]["result_type"] == "LINKS_ONLY"


@pytest.mark.parametrize("status", [302, 401, 429, 500])
@pytest.mark.parametrize("mode", ["web", "search"])
def test_http_errors(http, status, mode):
    http[1].status_code = status
    http[1].text = "test-secret"
    with pytest.raises(DesearchError, match=f"HTTP {status}") as error:
        Desearch()("hello", mode=mode)
    assert "test-secret" not in str(error.value)


@pytest.mark.parametrize("exception,message", [
    (requests.Timeout("test-secret"), "timed out"),
    (requests.ConnectionError("test-secret"), "transport error"),
])
def test_transport_errors(http, exception, message):
    http[0].side_effect = exception
    with pytest.raises(DesearchError, match=message) as error:
        Desearch()("hello")
    assert "test-secret" not in str(error.value)
    assert error.value.__suppress_context__


def test_invalid_json(http):
    http[1].json.side_effect = ValueError("test-secret")
    with pytest.raises(DesearchError, match="invalid JSON"):
        Desearch()("hello")


def test_missing_key(monkeypatch):
    monkeypatch.delenv("DESEARCH_API_KEY", raising=False)
    with pytest.raises(ValueError, match="DESEARCH_API_KEY"):
        DesearchClient()


@pytest.mark.parametrize("kwargs,error", [
    ({"mode": "wrong"}, ValueError), ({"limit": 0}, ValueError),
    ({"limit": True}, ValueError), ({"limit": 1.5}, ValueError),
    ({"query": 42}, TypeError), ({"query": ["ok", 42]}, TypeError),
])
def test_invalid_inputs(http, kwargs, error):
    with pytest.raises(error):
        Desearch()(**{"query": "hello", **kwargs})
    http[0].assert_not_called()


def test_timeout_validation(http):
    with pytest.raises(ValueError, match="timeout"):
        DesearchClient(timeout=0)


def test_tools(http):
    expected = Desearch()("hello", limit=1)
    assert json.loads(desearch_search("hello", 1)) == expected
    assert json.loads(DesearchTool().search("hello", 1)) == expected


def test_agent_tool_factory(http):
    pytest.importorskip("smolagents")
    # Exercise txtai's actual conversion without downloading an LLM.
    from txtai.agent.tool.factory import ToolFactory

    tools = ToolFactory.create({"tools": [desearch_search, DesearchTool()]})
    for tool in tools:
        assert json.loads(tool(query="hello", limit=1))[0]["title"] == "Example"
