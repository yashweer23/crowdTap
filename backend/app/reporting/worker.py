"""Run one CPU-bound report at a time outside the HTTP server."""
import asyncio
from contextlib import suppress
import logging

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

from app.analytics.explorer import AnalyticsError
from app.reporting.generate import generate
from app.reporting.store import LEASE, MAX_ATTEMPTS, LostLease, claim, owned_update
from app.schemas.reports import ReportRequest
from app.services.datasets import get_dataset

log = logging.getLogger(__name__)


async def renew(task):
    while True:
        await asyncio.sleep(20)
        await owned_update(task, lease_until=func.now()+LEASE)


async def process(task):
    loop = asyncio.get_running_loop()
    heartbeat = asyncio.create_task(renew(task))
    stage = "Loading saved snapshots"

    def progress(name):
        nonlocal stage
        stage = name
        asyncio.run_coroutine_threadsafe(owned_update(task, stage=name), loop).result()

    try:
        request = ReportRequest.model_validate(task.request)
        snapshots = [(await get_dataset(i)).model_dump(mode="json") for i in request.snapshot_ids]
        payload = await asyncio.to_thread(generate, request, snapshots, task.created_at.isoformat(), task.reuse, progress)
        await owned_update(task, state="completed", stage="Completed", payload=payload,
                           token=None, lease_until=None, reuse=None, error=None)
    except LostLease:
        log.info("Report ownership transferred: %s", task.id)
    except Exception as exc:
        permanent = isinstance(exc, AnalyticsError)
        failed = permanent or task.attempts >= MAX_ATTEMPTS
        message = str(exc) if permanent else f"Could not generate {stage}. Retry this report."
        log.warning("Report %s failed at %s (%s)", task.id, stage, type(exc).__name__)
        await owned_update(task, state="failed" if failed else "queued", error=message,
                           stage=stage, token=None, lease_until=None)
    finally:
        heartbeat.cancel()
        with suppress(asyncio.CancelledError, LostLease, SQLAlchemyError):
            await heartbeat


async def report_loop():
    while True:
        try:
            task = await claim()
            if task:
                await process(task)
                continue
        except (LostLease, SQLAlchemyError) as exc:
            log.warning("Report job unavailable (%s)", type(exc).__name__)
        await asyncio.sleep(2)


async def main():
    from app.discovery import schedule
    await asyncio.gather(report_loop(), schedule())


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())

