"""Daily refresh in the report worker, or run once with python -m app.discovery."""
import asyncio
import logging
from datetime import date

import httpx
from sqlalchemy.exc import SQLAlchemyError

from app.analytics.discovery import measure, period
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import SessionFactory, engine
from app.providers.pageviews import PageviewProvider
from app.providers.wikipedia import WikipediaProvider
from app.services.datasets import save_dataset
from app.services.discovery import Catalogue, claim, default_cutoff, finish, result_for
from app.services.pageview_cache import PageviewCache
from app.services.pageviews import retrieve_pageviews
from app.services.topics import save_topic

log = logging.getLogger(__name__)
RUN_SECONDS = 180
MAX_REQUESTS = 72
POLL_SECONDS = 300


async def capture(title, category, cutoff, client, settings, seen, reference_dates=None):
    base = {"title": title, "category": category}
    async with asyncio.timeout(30):
        candidate, context = await WikipediaProvider(client, settings).resolve_title(title)
    identity = ("en.wikipedia", candidate.page_id)
    if identity in seen:
        return {**base, "status": "duplicate", "reason": f"Already counted as {seen[identity]}."}
    async with SessionFactory() as session:
        topic = await save_topic(session, candidate, context)
    seen[identity] = topic.canonical_title
    dates = reference_dates or period(cutoff)
    async with asyncio.timeout(settings.pageviews_budget_seconds):
        captured = await retrieve_pageviews(topic.id, dates["start"], dates["end"],
                                            PageviewProvider(client, settings), PageviewCache(), settings)
    if captured.freshness == "stale":
        raise AppError(503, "discovery_stale", "Only a stale fallback was available for part of this period.")
    if not captured.observation_count:
        raise AppError(503, "no_views", "No daily observations were available.")
    snapshot = await save_dataset(captured)
    if reference_dates:
        return {**base, "status": "prepared", "snapshot_id": str(snapshot.id),
                "observed_days": captured.observation_count}
    comparable, spike, momentum = measure(snapshot.payload, cutoff)
    base.update(title=captured.source.source_title, project=topic.project, page_id=topic.page_id,
                snapshot_id=str(snapshot.id), observed_days=captured.observation_count, comparable_days=comparable)
    if not comparable:
        return {**base, "status": "failed", "reason": "No weekday had all four observations."}
    return {**base, "status": "evaluated", "spike": spike, "momentum": momentum}


async def build(catalogue, cutoff, transport=None, *, reference_dates=None):
    settings = get_settings()
    topics, seen = [], {}
    requests = 0
    stopped = None

    async def pace(request):
        nonlocal requests, stopped
        if stopped or requests >= MAX_REQUESTS:
            stopped = stopped or "Refresh request limit reached."
            raise AppError(503, "discovery_limit", stopped)
        if requests:
            await asyncio.sleep(0.25)
        requests += 1

    try:
        async with asyncio.timeout(RUN_SECONDS), httpx.AsyncClient(
            headers={"User-Agent": settings.wikipedia_user_agent, "Accept": "application/json"},
            timeout=settings.wikipedia_timeout_seconds, transport=transport,
            event_hooks={"request": [pace]}, follow_redirects=False,
        ) as client:
            for category, title in catalogue.entries:
                if stopped:
                    break
                try:
                    row = await capture(title, category, cutoff, client, settings, seen, reference_dates)
                except AppError as exc:
                    row = {"status": "failed", "reason": exc.message}
                    if exc.code in ("provider_rate_limited", "pageviews_rate_limited"):
                        stopped = "Skipped after provider rate limiting."
                except TimeoutError:
                    row = {"status": "failed", "reason": "Article retrieval timed out."}
                except (SQLAlchemyError, ValueError) as exc:
                    log.warning("Discovery capture failed for %s (%s)", title, type(exc).__name__)
                    row = {"status": "failed", "reason": "Could not validate or store this snapshot."}
                topics.append({"category": category, "title": title, **row})
    except TimeoutError:
        stopped = "Daily refresh deadline reached."
    for category, title in catalogue.entries[len(topics):]:
        topics.append({"category": category, "title": title, "status": "failed", "reason": stopped})
    if reference_dates:
        return {"topics": topics, "provider_requests": requests}
    return {**result_for(catalogue, cutoff, topics), "provider_requests": requests}


async def refresh(cutoff: date | None = None, *, retry=False, catalogue=None, transport=None):
    catalogue = catalogue or Catalogue.load()
    cutoff = cutoff or default_cutoff()
    token = await claim(catalogue, cutoff, retry)
    if not token:
        return "skipped"
    result = await build(catalogue, cutoff, transport)
    state = await finish(catalogue, cutoff, token, result)
    log.info("Discovery %s for %s: evaluated %s/%s, %s requests", state, cutoff,
             result["evaluated"], result["size"], result["provider_requests"])
    for topic in result["topics"]:
        if topic["status"] != "evaluated":
            log.warning("%s: %s", topic["title"], topic["reason"])
    return state


async def schedule():
    while True:
        try:
            await refresh()
        except Exception as exc:
            # Keep the independent report loop available on configuration or database errors.
            log.warning("Discovery unavailable (%s)", type(exc).__name__)
        await asyncio.sleep(POLL_SECONDS)


async def once():
    try:
        state = await refresh(retry=True)
        if state == "skipped":
            log.info("No change. This key is published, running or out of attempts.")
        return 1 if state == "failed" else 0
    finally:
        await engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    raise SystemExit(asyncio.run(once()))

