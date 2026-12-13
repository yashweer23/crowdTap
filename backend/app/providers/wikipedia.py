"""English Wikipedia Action API adapter; no persistence or pageview requests."""
import asyncio
from html.parser import HTMLParser
from urllib.parse import quote

import httpx

from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.topics import ArticleCandidate, ResolutionContext

API_URL = "https://en.wikipedia.org/w/api.php"
METADATA = {
    "prop": "info|pageprops|extracts", "inprop": "url",
    "ppprop": "disambiguation", "exintro": "1", "explaintext": "1",
    "exchars": "400", "exlimit": "20",
}


def unexpected() -> AppError:
    return AppError(502, "provider_response_invalid", "Wikipedia returned an unexpected response. Please try again.")


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def plain_text(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise unexpected()
    parser = PlainText()
    parser.feed(value)
    parser.close()
    return " ".join("".join(parser.parts).split())[:500] or None


def pages(query: dict) -> list[dict]:
    result = query.get("pages")
    if not isinstance(result, list) or any(not isinstance(page, dict) for page in result):
        raise unexpected()
    return result


def article(page: dict) -> ArticleCandidate | None:
    if "missing" in page or "invalid" in page:
        return None
    if (type(page.get("pageid")) is not int or page["pageid"] <= 0
            or not isinstance(page.get("title"), str) or not page["title"]
            or type(page.get("ns")) is not int):
        raise unexpected()
    if page["ns"] != 0:
        return None
    props = page.get("pageprops", {})
    if not isinstance(props, dict):
        raise unexpected()
    # Construct the link from the authoritative title with a fixed HTTPS origin.
    return ArticleCandidate(
        page_id=page["pageid"], title=page["title"],
        article_url="https://en.wikipedia.org/wiki/" + quote(page["title"].replace(" ", "_"), safe=""),
        description=plain_text(page.get("extract")),
        is_disambiguation="disambiguation" in props,
    )


class WikipediaProvider:
    def __init__(self, client: httpx.AsyncClient, settings: Settings):
        self.client = client
        self.settings = settings

    async def _request(self, params: dict[str, str]) -> dict:
        params = {"action": "query", "format": "json", "formatversion": "2", "maxlag": "5", **params}
        for attempt in range(self.settings.wikipedia_max_retries + 1):
            retry_after = 0.5 * (2 ** attempt)
            try:
                async with asyncio.timeout(self.settings.wikipedia_timeout_seconds):
                    response = await self.client.get(API_URL, params=params)
                if response.status_code == 429 or response.status_code in {500, 502, 503, 504}:
                    rate_limited = response.status_code == 429
                    failure = AppError(503, "provider_rate_limited" if rate_limited else "provider_unavailable",
                        "Wikipedia is rate limiting requests. Please try again later." if rate_limited
                        else "Wikipedia is temporarily unavailable. Please try again.")
                    if "Retry-After" in response.headers:
                        try:
                            retry_after = max(0.0, float(response.headers["Retry-After"]))
                        except ValueError:
                            # Do not retry early when the server supplies an HTTP date.
                            raise failure
                elif response.status_code != 200:
                    raise AppError(502, "provider_unavailable", "Wikipedia could not be reached. Please try again later.")
                else:
                    try:
                        data = response.json()
                    except ValueError:
                        raise unexpected() from None
                    if not isinstance(data, dict):
                        raise unexpected()
                    if "error" in data:
                        error = data["error"]
                        if not isinstance(error, dict):
                            raise unexpected()
                        if error.get("code") in {"maxlag", "ratelimited"}:
                            failure = AppError(503, "provider_rate_limited", "Wikipedia is busy or rate limiting requests. Please try again later.")
                            retry_after = 2.0
                        else:
                            raise unexpected()
                    else:
                        if not isinstance(data.get("query"), dict):
                            raise unexpected()
                        return data["query"]
            except (httpx.TimeoutException, TimeoutError):
                failure = AppError(504, "provider_timeout", "Wikipedia took too long to respond. Please try again.")
            except httpx.RequestError:
                failure = AppError(503, "provider_unavailable", "Wikipedia could not be reached. Please try again.")
            if attempt >= self.settings.wikipedia_max_retries or retry_after > 2:
                raise failure
            await asyncio.sleep(retry_after)
        raise unexpected()

    async def search(self, query: str, limit: int) -> list[ArticleCandidate]:
        result = await self._request({"list": "search", "srsearch": query,
            "srnamespace": "0", "srlimit": str(limit), "srprop": "snippet"})
        matches = result.get("search")
        if not isinstance(matches, list) or len(matches) > limit:
            raise unexpected()
        if not matches:
            return []
        if any(not isinstance(item, dict) or type(item.get("pageid")) is not int
               or item["pageid"] <= 0 for item in matches):
            raise unexpected()
        metadata = await self._request({**METADATA, "pageids": "|".join(str(item["pageid"]) for item in matches)})
        metadata_pages = pages(metadata)
        expected_ids = {item["pageid"] for item in matches}
        if {page.get("pageid") for page in metadata_pages if type(page.get("pageid")) is int} != expected_ids:
            raise unexpected()
        by_id = {}
        for page in metadata_pages:
            candidate = article(page)
            if candidate:
                by_id[candidate.page_id] = candidate
        candidates = []
        for match in matches:
            candidate = by_id.get(match["pageid"])
            if candidate:
                if candidate.description is None:
                    candidate.description = plain_text(match.get("snippet"))
                candidates.append(candidate)
        return candidates

    async def resolve_title(self, title: str) -> tuple[ArticleCandidate, ResolutionContext]:
        """An explicitly configured title is a selection, never a fuzzy search."""
        result = await self._request({**METADATA, "titles": title})
        matches = pages(result)
        if len(matches) != 1:
            raise unexpected()
        page = matches[0]
        if "missing" in page or "invalid" in page:
            raise AppError(404, "article_not_found", "The monitored title could not be resolved.")
        page_id = page.get("pageid")
        if type(page_id) is not int or page_id <= 0:
            raise unexpected()
        if "redirect" in page:
            return await self.resolve(page_id, title)
        return self._resolved(result, page_id, title)

    async def resolve(self, page_id: int, query: str) -> tuple[ArticleCandidate, ResolutionContext]:
        result = await self._request({**METADATA, "pageids": str(page_id), "redirects": "1"})
        return self._resolved(result, page_id, query)

    @staticmethod
    def _resolved(result: dict, page_id: int, query: str) -> tuple[ArticleCandidate, ResolutionContext]:
        resolved_pages = pages(result)
        if len(resolved_pages) > 1:
            raise unexpected()
        candidate = article(resolved_pages[0]) if resolved_pages else None
        if candidate is None:
            raise AppError(404, "article_not_found", "This article is missing or cannot be resolved. Search again and choose a specific article.")
        if candidate.is_disambiguation:
            raise AppError(422, "disambiguation_page", "This is a disambiguation page. Please choose a specific article instead.")
        redirects = result.get("redirects", [])
        if not isinstance(redirects, list) or any(not isinstance(item, dict)
                or not isinstance(item.get("from"), str) or not isinstance(item.get("to"), str)
                for item in redirects):
            raise unexpected()
        selected_title = redirects[0]["from"] if redirects else candidate.title
        if not redirects and candidate.page_id != page_id:
            raise unexpected()
        return candidate, ResolutionContext(
            original_query=query, selected_page_id=page_id, selected_title=selected_title,
            canonical_title=candidate.title, redirected=bool(redirects),
        )
