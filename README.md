# desearch-txtai

Use the Desearch Search API in a txtai pipeline. The package also includes
web search tools for txtai agents. Python 3.10 or newer is required.

## Install

From a checkout of [desearch-txtai](https://github.com/Desearch-ai/desearch-txtai),
run the following command in your virtual environment.

```bash
pip install .
```

Set `DESEARCH_API_KEY` in your environment with a key from Desearch. You can
also pass `api_key` directly to `Desearch`, `DesearchClient`, or `DesearchTool`.
Requests have a configurable timeout in seconds (default 30).

## Search API

```python
from desearch_txtai import Desearch

search = Desearch(timeout=30)
results = search("txtai semantic search", mode="search", limit=5)
for result in results:
    print(result["title"], result["url"])
    print(result["snippet"])
```

Each result has `title`, `url`, and `snippet` string fields. The pipeline joins
matching passages from `highlights` into the snippet. Missing fields are empty
strings. A list of queries returns a list of result lists in the same order.

The [Search API](https://api.desearch.ai/openapi.json) accepts counts of 10,
15, or 20. The pipeline requests the smallest count that covers `limit`, up
to 20, and trims the results to `limit`. The example requests 10 results and
shows up to 5. For the raw response, use `DesearchClient().search(query, count=10)`.

## Other pipeline modes

- `web` remains the default. It fetches the first page and returns up to
  `limit` results. Use `DesearchClient().web(query, start=0)` for a raw page.
- `x` searches X posts and sends `limit` as the count. The raw method is
  `DesearchClient().x(query, count=10)`.

### AI Search compatibility for existing customers only

Existing customers can keep using `ai` for non-streaming AI Search and
`links` for web links. Both send `limit` as the count. The corresponding
client methods are `ai(prompt, count=10, result_type="LINKS_WITH_SUMMARIES")`
and `links(prompt, count=10)`.

## Errors

Empty or unrecognized response envelopes return an empty list. Failed
requests raise `DesearchError` with the HTTP status when available. Transport
failures and invalid JSON also raise this error.

## Agent tool

Install txtai's agent dependencies from the checkout.

```bash
pip install '.[agent]'
```

```python
from desearch_txtai import DesearchTool, desearch_search

tools = [desearch_search]
# To configure the timeout or supply an explicit key, use the tool object.
configured_tools = [DesearchTool(timeout=60)]
```

Pass either list as `tools` to a txtai `Agent` with your configured language
model. Both tools use web mode, accept `query` and optional `limit` (default 5)
and return a JSON string of search results.

## Tests

```bash
pip install -e '.[test]'
pytest
```

Unit tests mock HTTP and require no network. With `DESEARCH_API_KEY` set,
the suite also makes a billable live request for each of the web and search modes.

MIT licensed. Copyright 2026 Desearch.
