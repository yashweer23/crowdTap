"""Fixed Wikimedia Analytics endpoint; validate a complete chunk before caching."""
import asyncio
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
import re
import time
from urllib.parse import quote

import httpx

from app.core.config import Settings
from app.core.errors import AppError

BASE_URL = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article"


def invalid_response() -> AppError:
    return AppError(502, "pageviews_invalid_response", "Wikimedia returned inconsistent pageview data. Please retry later.")


def budget_error() -> AppError:
    return AppError(504, "pageviews_budget_exhausted", "The retrieval time budget was reached. Retry to continue from cached progress.")


def title_key(title: str) -> str:
    # Canonical titles are already resolved by MediaWiki; its DB key uses underscores.
    # Do not lowercase or URL-decode titles: that could identify a different article.
    return title.replace(" ", "_")


def parse_observations(payload: object, title: str, start: date, end: date) -> dict[date, int]:
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        raise invalid_response()
    if len(payload["items"]) > (end - start).days + 1:
        raise invalid_response()
    result: dict[date, int] = {}
    for item in payload["items"]:
        if not isinstance(item, dict):
            raise invalid_response()
        if (item.get("project") not in ("en.wikipedia", "en.wikipedia.org")
                or item.get("access") != "all-access" or item.get("agent") != "user"
                or item.get("granularity") != "daily"
                or not isinstance(item.get("article"), str)
                or title_key(item["article"]) != title_key(title)):
            raise invalid_response()
        stamp = item.get("timestamp")
        if not isinstance(stamp, str) or not re.fullmatch(r"[0-9]{8}00", stamp):
            raise invalid_response()
        try:
            day = datetime.strptime(stamp, "%Y%m%d%H").date()
        except ValueError:
            raise invalid_response() from None
        views = item.get("views")
        if (not start <= day <= end or day in result
                or type(views) is not int or not 0 <= views <= 2**63 - 1):
            raise invalid_response()
        result[day] = views
    return result


class PageviewProvider:
    def __init__(self, client: httpx.AsyncClient, settings: Settings):
        self.client = client
        self.settings = settings
        self.request_count = 0

    async def fetch(self, title: str, start: date, end: date, deadline: float) -> dict[date, int]:
        encoded = quote(title_key(title), safe="")
        url = f"{BASE_URL}/en.wikipedia/all-access/user/{encoded}/daily/{start:%Y%m%d}00/{end:%Y%m%d}00"
        for attempt in range(self.settings.wikipedia_max_retries + 1):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise budget_error()
            delay = 0.5 * (2 ** attempt)
            try:
                self.request_count += 1
                async with asyncio.timeout(min(remaining, self.settings.wikipedia_timeout_seconds)):
                    response = await self.client.get(url)
                if response.status_code == 200:
                    try:
                        payload = response.json()
                    except ValueError:
                        raise invalid_response() from None
                    return parse_observations(payload, title, start, end)
                if response.status_code == 404:
                    # Only a structured Analytics not-found response means unavailable data.
                    # Proxy HTML/unknown 404s remain provider failures, not cached absence.
                    try:
                        missing = response.json()
                    except ValueError:
                        raise invalid_response() from None
                    if (isinstance(missing, dict) and missing.get("type") in (
                            "https://mediawiki.org/wiki/HyperSwitch/errors/not_found",
                            "https://mediawiki.org/wiki/HyperSwitch/errors/not_found#",
                        )):
                        return {}
                    raise invalid_response()
                if response.status_code not in {429, 500, 502, 503, 504}:
                    raise AppError(502, "pageviews_unavailable", "Wikimedia pageviews are unavailable. Please try again later.")
                limited = response.status_code == 429
                failure = AppError(503, "pageviews_rate_limited" if limited else "pageviews_unavailable",
                    "Wikimedia is rate limiting requests. Please try again later." if limited
                    else "Wikimedia pageviews are temporarily unavailable. Please try again.")
                retry = response.headers.get("Retry-After")
                if retry:
                    try:
                        if retry.isdigit():
                            delay = float(retry)
                        else:
                            retry_date = parsedate_to_datetime(retry)
                            if retry_date.tzinfo is None:
                                retry_date = retry_date.replace(tzinfo=timezone.utc)
                            delay = max(0, (retry_date - datetime.now(timezone.utc)).total_seconds())
                    except (ValueError, TypeError, OverflowError):
                        raise failure from None
            except (httpx.TimeoutException, TimeoutError):
                failure = AppError(504, "pageviews_timeout", "Wikimedia pageview retrieval timed out. Please try again.")
            except httpx.RequestError:
                failure = AppError(503, "pageviews_unavailable", "Wikimedia pageviews could not be reached. Please try again.")
            # Never shorten a server-requested delay. Stop instead if it exceeds the budget.
            if attempt >= self.settings.wikipedia_max_retries or delay >= deadline - time.monotonic():
                raise failure
            await asyncio.sleep(delay)
        raise invalid_response()
