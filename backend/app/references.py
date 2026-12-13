"""Explicit, bounded historical collection. Never invoked by similarity or the daily scheduler."""
import argparse
import asyncio
from datetime import date
import logging

from app.analytics.similarity import DAY, LOOKBACK
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import engine
from app.discovery import build
from app.services.discovery import Catalogue
from app.services.pageviews import FIRST_DAY, validate_dates


async def prepare(end: date):
    settings = get_settings()
    days = min(LOOKBACK, settings.pageviews_max_span_days)
    start = max(FIRST_DAY, end-(days-1)*DAY)
    dates = {"start": start.isoformat(), "end": end.isoformat()}
    validate_dates(**dates, settings=settings)
    print(f"Preparing {start} to {end} UTC for monitored articles.")
    try:
        result = await build(Catalogue.load(), end, reference_dates=dates)
        for topic in result["topics"]:
            detail = topic.get("reason") or f"{topic['observed_days']} observed days, snapshot {topic['snapshot_id']}"
            print(topic["title"], detail)
        print("Provider requests", result["provider_requests"])
        return 0 if any(t["status"] == "prepared" for t in result["topics"]) else 1
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--end", type=date.fromisoformat, required=True, help="Last reference day (UTC, YYYY-MM-DD)")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        raise SystemExit(asyncio.run(prepare(parser.parse_args().end)))
    except AppError as exc:
        parser.error(exc.message)

