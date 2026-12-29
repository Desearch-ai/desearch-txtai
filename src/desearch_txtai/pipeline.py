"""txtai pipeline and response normalization."""

from txtai.pipeline import Pipeline

from .client import DesearchClient


def normalize(response, *, use_highlights=False):
    """Extract result records from common Desearch response envelopes."""
    if isinstance(response, list):
        records = response
    elif isinstance(response, dict):
        records = []
        for key in ("data", "search_results", "results", "organic_results", "tweets"):
            value = response.get(key)
            if isinstance(value, (list, dict)):
                records = normalize(value, use_highlights=use_highlights)
                if records:
                    return records
        return []
    else:
        return []

    output = []
    for item in records:
        if not isinstance(item, dict):
            continue
        def field(*names):
            return next((str(item[name]) for name in names if item.get(name) is not None), "")
        snippet = field("snippet", "description", "text", "summary")
        highlights = item.get("highlights")
        if use_highlights and not snippet and isinstance(highlights, list):
            snippet = " ".join(text for text in highlights if isinstance(text, str))
        result = {
            "title": field("title", "name"),
            "url": field("url", "link", "tweet_url"),
            "snippet": snippet,
        }
        if any(result.values()):
            output.append(result)
    return output


class Desearch(Pipeline):
    """Search Desearch and return dictionaries with title, url and snippet."""

    def __init__(self, api_key: str | None = None, timeout: float = 30):
        self.client = DesearchClient(api_key, timeout)

    def __call__(self, query: str | list[str], mode: str = "web", limit: int = 10):
        """Search one query or a list of queries, preserving the input shape.

        Search mode requests the smallest supported count covering limit, up to 20.
        Web mode fetches the first page. Other modes send limit as the API count.
        The ai and links modes are for existing AI Search customers.
        """
        if mode not in ("search", "web", "ai", "links", "x"):
            raise ValueError("mode must be search, web, ai, links or x.")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer.")
        if isinstance(query, list):
            if not all(isinstance(value, str) for value in query):
                raise TypeError("queries must be strings.")
            return [self(value, mode, limit) for value in query]
        if not isinstance(query, str):
            raise TypeError("query must be a string or list of strings.")
        if mode == "search":
            counts = self.client.SEARCH_COUNTS
            count = next((n for n in counts if n >= limit), counts[-1])
            response = self.client.search(query, count)
        elif mode == "web":
            response = self.client.web(query)
        else:
            response = getattr(self.client, mode)(query, limit)
        return normalize(response, use_highlights=mode == "search")[:limit]
