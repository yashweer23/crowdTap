from datetime import date, datetime, timedelta, timezone
import re
import time
from uuid import UUID

from app.core.config import Settings
from app.core.errors import AppError
from app.providers.pageviews import PageviewProvider, budget_error
from app.schemas.pageviews import DateRange, Observation, PageviewsResponse, RetrievalInfo, RetrievalWarning
from app.services.pageview_cache import CachedDay, PageviewCache

FIRST_DAY = date(2015, 7, 1)
MAX_CHUNKS = 12


def days_between(start: date, end: date) -> list[date]:
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def ranges(days: list[date], chunk_size: int = 1096) -> list[DateRange]:
    result: list[DateRange] = []
    for day in sorted(set(days)):
        if (result and day == result[-1].end + timedelta(days=1)
                and (day - result[-1].start).days < chunk_size):
            result[-1].end = day
        else:
            result.append(DateRange(start=day, end=day))
    return result


def validate_dates(start: str, end: str, settings: Settings) -> tuple[date, date]:
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", start) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", end):
            raise ValueError
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError:
        raise AppError(422, "invalid_date_range", "Use valid dates in YYYY-MM-DD format.") from None
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
    if first > last:
        raise AppError(422, "invalid_date_range", "Start date must not be after end date.")
    if first < FIRST_DAY or last > yesterday:
        raise AppError(422, "invalid_date_range", f"Dates must be between 2015-07-01 and {yesterday.isoformat()} (yesterday UTC), inclusive.")
    if (last - first).days + 1 > settings.pageviews_max_span_days:
        raise AppError(422, "date_range_too_large", f"Request at most {settings.pageviews_max_span_days} days at a time, including both endpoints.")
    return first, last


def needs_fetch(row: CachedDay | None, now: datetime, settings: Settings) -> bool:
    if row is None or row.state == "failed":
        return True
    if row.state == "missing":
        return row.retry_at is None or row.retry_at <= now
    recent = row.date >= now.date() - timedelta(days=settings.pageviews_recent_days)
    return recent and (row.retrieved_at is None or
                       (now - row.retrieved_at).total_seconds() >= settings.pageviews_freshness_seconds)


def is_stale(row: CachedDay, now: datetime, settings: Settings) -> bool:
    return row.state != "observed" or needs_fetch(row, now, settings)


async def retrieve_pageviews(topic_id: UUID, start: str, end: str, provider: PageviewProvider,
                            cache: PageviewCache, settings: Settings) -> PageviewsResponse:
    first, last = validate_dates(start, end, settings)
    started = datetime.now(timezone.utc)
    # Reserve a small part of the endpoint's total budget for final cache writes/read.
    finish_reserve = min(5, settings.pageviews_budget_seconds / 4)
    deadline = time.monotonic() + settings.pageviews_budget_seconds - finish_reserve
    series_id, source = await cache.open(topic_id)
    days = days_between(first, last)
    before = await cache.read(series_id, first, last)
    needed = ranges([day for day in days if needs_fetch(before.get(day), started, settings)], settings.pageviews_chunk_days)
    fetched: list[DateRange] = []
    failed: list[DateRange] = []
    deferred: list[DateRange] = []
    refreshed: dict[date, datetime] = {}
    errors: list[AppError] = []
    warnings = [RetrievalWarning(code="title_history", message=
        "Counts use the exact source title shown. Title changes and separately counted redirects can affect historical coverage; previous titles and redirects are not combined.")]
    for index, span in enumerate(needed):
        if time.monotonic() >= deadline or index >= MAX_CHUNKS:
            deferred = needed[index:]
            error = budget_error()
            errors.append(error)
            warnings.append(RetrievalWarning(code=error.code, message=error.message, ranges=deferred))
            break
        attempted_at = datetime.now(timezone.utc)
        error = None
        observations = {}
        try:
            observations = await provider.fetch(source.source_title, span.start, span.end, deadline)
        except AppError as exc:
            error = exc
            errors.append(exc)
            failed.append(span)
            warnings.append(RetrievalWarning(code=exc.code, message=exc.message, ranges=[span]))
        completed = datetime.now(timezone.utc)
        await cache.record(series_id, days_between(span.start, span.end), observations,
                           attempted_at, completed,
                           completed + timedelta(seconds=settings.pageviews_missing_retry_seconds),
                           error.code if error else None)
        if error is None:
            fetched.append(span)
            refreshed.update({day: completed for day in observations})
        if error and error.code in {"pageviews_rate_limited", "pageviews_budget_exhausted"}:
            deferred = needed[index + 1:]
            break
    rows = await cache.read(series_id, first, last) if needed else before
    completed = datetime.now(timezone.utc)
    observations_out = [Observation(date=day, views=rows[day].views,
        retrieved_at=rows[day].retrieved_at, stale=is_stale(rows[day], completed, settings),
        origin="upstream" if refreshed.get(day) == rows[day].retrieved_at else "cache")
        for day in days if day in rows and rows[day].views is not None]
    if not observations_out and errors:
        raise errors[0]
    missing = ranges([day for day in days if day not in rows or rows[day].views is None])
    unavailable = ranges([day for day in days if day in rows and rows[day].state == "missing"])
    if unavailable:
        warnings.append(RetrievalWarning(code="unavailable_days", message=
            "Wikimedia returned no observation for these dates. Missing values are not zero; cached fallbacks, if any, are stale.", ranges=unavailable))
    stale = any(item.stale for item in observations_out)
    if stale:
        warnings.append(RetrievalWarning(code="stale_cache", message="Some observations are older cached values awaiting a successful refresh."))
    if deferred:
        warnings.append(RetrievalWarning(code="deferred_ranges", message="These ranges were not fetched in this request. Retry to continue.", ranges=deferred))
    count = len(observations_out)
    coverage = "empty" if not count else "complete" if count == len(days) else "partial"
    upstream_count = sum(item.origin == "upstream" for item in observations_out)
    cache_count = count - upstream_count
    retry_times = [row.retry_at for row in rows.values() if row.state == "missing" and row.retry_at]
    next_retry = completed if errors or deferred else min(retry_times) if retry_times else None
    return PageviewsResponse(source=source, requested_range=DateRange(start=first, end=last),
        available_range=DateRange(start=observations_out[0].date, end=observations_out[-1].date) if count else None,
        observations=observations_out, observation_count=count, requested_days=len(days), missing_ranges=missing,
        coverage=coverage, status="partial" if count and (errors or stale or deferred) else coverage,
        freshness="unavailable" if not count else "stale" if stale else "fresh",
        origin="both" if upstream_count and cache_count else "upstream" if upstream_count else "cache" if cache_count else "none",
        retrieval=RetrievalInfo(requested_at=started, completed_at=completed, upstream_requests=provider.request_count,
            fetched_ranges=fetched, failed_ranges=failed, deferred_ranges=deferred, unavailable_ranges=unavailable,
            cache_observations=cache_count, upstream_observations=upstream_count, next_retry_at=next_retry), warnings=warnings)
