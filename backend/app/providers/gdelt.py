"""GDELT DOC 2.0 ArticleList metadata. Publisher URLs are never fetched."""
import asyncio
import json
from datetime import UTC, date, datetime, timedelta
import re
from urllib.parse import urlsplit

import httpx

from app.core.errors import AppError
from app.providers.wikipedia import plain_text

ENDPOINT = "https://api.gdeltproject.org/api/v2/doc/doc"
PROVIDER = "GDELT DOC 2.0 ArticleList"
LIMIT = 50
FIRST_DAY = date(2017, 1, 1)
RECENT_DAYS = 84
STAMP_LABEL = "Seen by GDELT (UTC)"


def invalid():
    return AppError(502, "news_unusable", "GDELT returned unusable article metadata. Please try again later.")


def parse_item(item):
    if not isinstance(item, dict):
        return None
    url, title, seen = (item.get(k) for k in ("url", "title", "seendate"))
    if not all(isinstance(v, str) and v for v in (url, title, seen)):
        return None
    if len(url) > 2048 or re.search(r'[\s\x00-\x1f<>\\"]', url) or not re.fullmatch(r"\d{8}T\d{6}Z", seen):
        return None
    try:
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None:
            return None
        host = parts.hostname.encode("idna").decode()
        if not re.fullmatch(r"[a-zA-Z0-9.-]+", host) or parts.port == 0:
            return None
        stamp = datetime.strptime(seen, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        title = plain_text(title.replace("\x00", ""))
        if not title or "\x00" in title:
            return None
        title.encode("utf-8")
    except (ValueError, AssertionError):
        return None
    return {"headline": title, "url": url, "domain": host, "seen_at": stamp.isoformat(),
            "timestamp_label": STAMP_LABEL}


async def request_list(client, params):
    # Retry only transient gateway failures. Never replay a timeout or a rate limit.
    for attempt in range(2):
        try:
            async with client.stream("GET", ENDPOINT, params=params, follow_redirects=False) as response:
                if response.status_code in (502, 503, 504) and not attempt and "retry-after" not in response.headers:
                    await asyncio.sleep(0.5)
                    continue
                if response.status_code == 429:
                    raise AppError(503, "news_rate_limited", "GDELT is rate limiting searches. Try again later.")
                if response.status_code != 200:
                    raise AppError(502, "news_unavailable", "GDELT could not complete the search. Try again later.")
                buf = bytearray()
                async for chunk in response.aiter_bytes():
                    buf.extend(chunk)
                    if len(buf) > 1_000_000:
                        raise invalid()
        except httpx.TimeoutException:
            raise AppError(504, "news_timeout", "GDELT timed out. Try the search again later.") from None
        except httpx.HTTPError:
            raise AppError(502, "news_unavailable", "GDELT is unreachable. Try again later.") from None
        try:
            data = json.loads(buf)
        except (ValueError, RecursionError):
            raise invalid() from None
        rows = data.get("articles") if isinstance(data, dict) else None
        if not isinstance(rows, list) or len(rows) > LIMIT or "error" in data:
            raise invalid()
        return rows


async def search_articles(client, query: str, start: date, end: date):
    if not 0 <= (end-start).days <= 6:
        raise AppError(422, "news_window", "Choose a spike with a valid seven-day search window.")
    if start < FIRST_DAY:
        return "unsupported", [], 0
    params = {"mode": "ArtList", "format": "json", "query": f'"{query}"', "maxrecords": LIMIT,
              "startdatetime": start.strftime("%Y%m%d000000"), "enddatetime": end.strftime("%Y%m%d235959")}
    try:
        async with asyncio.timeout(8):
            rows = await request_list(client, params)
    except TimeoutError:
        raise AppError(504, "news_timeout", "GDELT timed out. Try the search again later.") from None
    usable = [item for row in rows if (item := parse_item(row)) is not None]
    if rows and not usable:
        raise invalid()
    hits = [a for a in usable if start <= date.fromisoformat(a["seen_at"][:10]) <= end]
    if hits:
        return "in_window", hits, len(rows)
    # An empty historical response or ignored date filter cannot establish coverage.
    if rows or start < datetime.now(UTC).date() - timedelta(days=RECENT_DAYS):
        return "unverified", [], len(rows)
    return "empty", [], 0

