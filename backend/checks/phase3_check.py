"""Focused mocked failure/missing-day check. No real DB or live-data claims.
Run from backend/: POSTGRES_PASSWORD=<local value> uv run python -m checks.phase3_check
"""
import asyncio
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
import json
import time
from uuid import uuid4
from unittest.mock import patch

import httpx

from app.core.config import get_settings
from app.core.errors import AppError
from app.providers.pageviews import PageviewProvider, parse_observations
from app.schemas.pageviews import SeriesSource
from app.services.pageview_cache import CachedDay
from app.services.pageviews import retrieve_pageviews


class MemoryCache:
    """Small service-policy double; deliberately does not emulate PostgreSQL SQL."""
    def __init__(self):
        self.rows = {}
        self.id = uuid4()

    async def open(self, topic_id):
        return self.id, SeriesSource(topic_id=topic_id, page_id=1, source_title="Mock title", article_url="https://en.wikipedia.org/wiki/Mock_title")

    async def read(self, series_id, start, end):
        return {day: row for day, row in self.rows.items() if start <= day <= end}

    async def record(self, series_id, days, observations, attempted_at, completed_at, retry_at, error_code=None):
        for day in days:
            previous = self.rows.get(day)
            self.rows[day] = CachedDay(day, observations.get(day, previous.views if previous else None),
                completed_at if day in observations else previous.retrieved_at if previous else None,
                attempted_at, "failed" if error_code else "observed" if day in observations else "missing",
                retry_at if not error_code and day not in observations else None, error_code)


def item(stamp, views):
    return dict(project="en.wikipedia", article="Mock_title", access="all-access", agent="user", granularity="daily", timestamp=stamp, views=views)


async def main():
    settings = get_settings().model_copy(update={"wikipedia_max_retries": 0})
    cache, topic = MemoryCache(), uuid4()
    calls = []
    mode = "missing"

    def transport(request):
        calls.append(request.url.path)
        if mode == "failure":
            return httpx.Response(503, headers={"Retry-After": "120"})
        return httpx.Response(200, json={"items": [item("2020010100", 0), item("2020010300", 17)]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
        result = await retrieve_pageviews(topic, "2020-01-01", "2020-01-03", PageviewProvider(client, settings), cache, settings)
        assert result.status == "partial" and result.freshness == "fresh"
        assert [row.views for row in result.observations] == [0, 17]
        assert result.missing_ranges[0].start == date(2020, 1, 2)
        assert cache.rows[date(2020, 1, 2)].views is None
        again = await retrieve_pageviews(topic, "2020-01-01", "2020-01-03", PageviewProvider(client, settings), cache, settings)
        assert len(calls) == 1 and again.retrieval.upstream_requests == 0
        # Expired unavailable days must be retried; failures must not become zero.
        missing_day = date(2020, 1, 2)
        cache.rows[missing_day] = replace(cache.rows[missing_day], retry_at=datetime.now(timezone.utc) - timedelta(seconds=1))
        mode = "failure"
        partial = await retrieve_pageviews(topic, "2020-01-01", "2020-01-03", PageviewProvider(client, settings), cache, settings)
        assert partial.status == "partial" and partial.retrieval.failed_ranges
        assert calls[-1].endswith('/2020010200/2020010200')
        assert cache.rows[missing_day].state == "failed" and cache.rows[missing_day].views is None
        # A failed required refresh keeps real data, but marks it stale even with full coverage.
        cached_day = date(2020, 1, 1)
        cache.rows[cached_day] = replace(cache.rows[cached_day], state="failed")
        stale = await retrieve_pageviews(topic, "2020-01-01", "2020-01-01", PageviewProvider(client, settings), cache, settings)
        assert stale.coverage == "complete" and stale.status == "partial" and stale.freshness == "stale"
        assert stale.observations[0].views == 0 and stale.observations[0].stale
        try:
            await retrieve_pageviews(topic, "2020-02-01", "2020-02-02", PageviewProvider(client, settings), cache, settings)
        except AppError as error:
            assert error.code == "pageviews_unavailable"
        else:
            raise AssertionError("Provider failure without observations must remain an error")
        # Strict JSON and malformed series rejection; no storage occurs in parsing.
        json.dumps(stale.model_dump(mode="json"), allow_nan=False)
        for malformed in [item("2020010100", -1), item("2020010100", True), {**item("2020010100", 1), "article": "Different"}, {**item("2020010100", 1), "project": []}]:
            try:
                parse_observations({"items": [malformed]}, "Mock title", date(2020, 1, 1), date(2020, 1, 3))
            except AppError as error:
                assert error.code == "pageviews_invalid_response"
            else:
                raise AssertionError("Malformed observations must be rejected")
    # Retry-After exceeding the remaining budget must not be shortened or retried.
    rate_calls = []
    def limited(request):
        rate_calls.append(request.url.path)
        return httpx.Response(429, headers={"Retry-After": "120"})
    async with httpx.AsyncClient(transport=httpx.MockTransport(limited)) as client:
        provider = PageviewProvider(client, settings.model_copy(update={"wikipedia_max_retries": 2}))
        try:
            await provider.fetch("Mock title", date(2020, 1, 1), date(2020, 1, 3), time.monotonic() + 1)
        except AppError as error:
            assert error.code == "pageviews_rate_limited" and len(rate_calls) == 1
        else:
            raise AssertionError("Rate limit must remain an error")
    await check_endpoint_budget()
    print('Focused mocked check passed: missing vs zero, unavailable retry, partial failure, stale fallback, malformed data, Retry-After. PostgreSQL not exercised.')


async def check_endpoint_budget():
    from app.api.pageviews import pageviews
    settings = get_settings().model_copy(update={"pageviews_budget_seconds": 0.01})
    async def slow_cache(*args, **kwargs):
        await asyncio.sleep(1)
    with patch("app.api.pageviews.get_settings", return_value=settings), patch("app.api.pageviews.retrieve_pageviews", side_effect=slow_cache):
        try:
            await pageviews(uuid4(), "2020-01-01", "2020-01-02")
        except AppError as error:
            assert error.code == "pageviews_budget_exhausted" and error.status_code == 504
        else:
            raise AssertionError("Endpoint deadline must also bound cache work")
    print("Focused endpoint deadline check passed (mocked slow cache).")


if __name__ == "__main__":
    asyncio.run(main())
