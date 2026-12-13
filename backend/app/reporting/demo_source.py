"""Explicit synthetic demo builder. Never called by an HTTP route or worker."""
from datetime import date, timedelta
import json
from pathlib import Path

from app.analytics.preparation import prepare_dataset
from app.reporting.generate import generate
from app.schemas.reports import ReportRequest

SNAPSHOT_ID = "00000000-0000-4000-8000-000000000013"
REPORT_ID = "00000000-0000-4000-9000-000000000013"
STAMP = "2020-05-01T00:00:00Z"


def example():
    values = [0, None] + [100]*64 + [220] + [150]*28
    days = [(date(2020, 1, 1) + timedelta(days=i)).isoformat() for i in range(len(values))]
    raw = {
        "source": {"topic_id": SNAPSHOT_ID, "project": "en.wikipedia", "page_id": 1,
                   "source_title": "Illustrative article", "article_url": None, "description": "Synthetic demonstration",
                   "access": "all-access", "agent": "user", "granularity": "daily"},
        "requested_range": {"start": days[0], "end": days[-1]},
        "observations": [{"date": d, "views": v, "origin": "cache", "stale": False, "retrieved_at": None}
                         for d, v in zip(days, values) if v is not None],
        "origin": "synthetic", "status": "partial", "freshness": "fresh",
        "retrieval": {"synthetic": True, "upstream_requests": 0, "retrieved_at": None},
        "warnings": [{"code": "synthetic", "message": "Synthetic demonstration. Dates, identifiers and counts "
                      "are illustrative. No Wikimedia observations were retrieved.", "ranges": []}],
    }
    payload = prepare_dataset(raw)
    snapshot = {"id": SNAPSHOT_ID, "created_at": STAMP, "content_hash": payload["content_hash"],
                "policy_version": payload["policy_version"], "payload": payload}
    request = ReportRequest(action_id=REPORT_ID, snapshot_ids=[SNAPSHOT_ID], sections=["decay"],
                            title="Synthetic demonstration · A spike and a higher plateau")
    return generate(request, [snapshot], STAMP, demo=True)


if __name__ == "__main__":
    Path(__file__).with_name("demo.json").write_text(json.dumps(example(), allow_nan=False, ensure_ascii=False,
                                                                separators=(",", ":")) + "\n")

