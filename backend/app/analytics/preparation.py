"""Pure, deterministic daily dataset preparation. Standard library only."""
from copy import deepcopy
from datetime import date, timedelta
import hashlib
import json
import re
from uuid import UUID

POLICY_VERSION = "daily-calendar-v1"
SOURCE_DIMENSIONS = ("project", "page_id", "source_title", "access", "agent", "granularity")


class PreparationError(ValueError):
    """Invalid input is rejected; no repaired or partially discarded dataset is produced."""


def canonical_json(value: object) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise PreparationError("Dataset input must contain only finite, JSON-compatible values.") from exc


def daily_date(value: object) -> date:
    if type(value) is not str or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise PreparationError("Observation and range dates must use YYYY-MM-DD.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise PreparationError("Dataset contains an invalid calendar date.") from exc


def segments(days: list[date]) -> list[dict]:
    result = []
    for day in sorted(days):
        if result and day == date.fromisoformat(result[-1]["end"]) + timedelta(days=1):
            result[-1]["end"] = day.isoformat()
            result[-1]["count"] += 1
        else:
            result.append({"start": day.isoformat(), "end": day.isoformat(), "count": 1})
    return result


def reason(code: str, message: str) -> dict:
    return {"code": code, "message": message}


def prepare_dataset(captured: dict) -> dict:
    """Consume one captured Phase 3 result, without I/O, clock reads or mutation.

    Source identity is inherited by its observations. If a row additionally
    supplies source dimensions, they must match exactly. Provenance is copied,
    but only the declared data-content fields contribute to the content hash.
    """
    if not isinstance(captured, dict):
        raise PreparationError("Expected a captured retrieval object.")
    canonical_json(captured)
    source = captured.get("source")
    requested = captured.get("requested_range")
    rows = captured.get("observations")
    if not isinstance(source, dict) or not isinstance(requested, dict) or not isinstance(rows, list):
        raise PreparationError("Source, requested range and observations are required.")
    for name, required in {"project": "en.wikipedia", "access": "all-access", "agent": "user", "granularity": "daily"}.items():
        if source.get(name) != required:
            raise PreparationError(f"Unsupported or inconsistent source dimension: {name}.")
    if type(source.get("page_id")) is not int or source["page_id"] <= 0:
        raise PreparationError("Source page ID must be a positive integer.")
    if type(source.get("source_title")) is not str or not source["source_title"].strip():
        raise PreparationError("An exact source article title is required.")
    try:
        UUID(source["topic_id"])
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        raise PreparationError("A valid internal topic identity is required.") from exc
    first, last = daily_date(requested.get("start")), daily_date(requested.get("end"))
    expected = (last - first).days + 1
    if not 1 <= expected <= 1096:
        raise PreparationError("Dataset range must contain between 1 and 1096 inclusive days.")
    by_date = {}
    for row in rows:
        if not isinstance(row, dict):
            raise PreparationError("Every observation must be an object.")
        day = daily_date(row.get("date"))
        if not first <= day <= last:
            raise PreparationError("An observation falls outside the requested range.")
        if day in by_date:
            raise PreparationError("Duplicate observation dates are not permitted.")
        count = row.get("views")
        if type(count) is not int or not 0 <= count <= 2**63 - 1:
            raise PreparationError("Observed pageviews must be nonnegative integers; no numeric coercion is applied.")
        if "missing" in row and row["missing"] is not False:
            raise PreparationError("A retrieved observation cannot be marked missing.")
        row_source = row.get("source", {})
        if not isinstance(row_source, dict):
            raise PreparationError("Observation source must be an object.")
        for dimension in SOURCE_DIMENSIONS:
            if ((dimension in row and (type(row[dimension]) is not type(source[dimension]) or row[dimension] != source[dimension]))
                    or (dimension in row_source and (type(row_source[dimension]) is not type(source[dimension]) or row_source[dimension] != source[dimension]))):
                raise PreparationError(f"Observation source mismatch: {dimension}.")
        if type(row.get("stale")) is not bool or row.get("origin") not in ("cache", "upstream"):
            raise PreparationError("Observation freshness and origin are required.")
        by_date[day] = deepcopy(row)
    freshness = captured.get("freshness")
    retrieval_status = captured.get("status")
    if freshness not in ("fresh", "stale", "unavailable") or retrieval_status not in ("complete", "partial", "empty"):
        raise PreparationError("Valid retrieval status and freshness are required.")
    if not isinstance(captured.get("retrieval"), dict):
        raise PreparationError("Retrieval provenance is required.")
    actual = len(by_date)
    if (not actual and freshness != "unavailable") or (actual and freshness == "unavailable"):
        raise PreparationError("Freshness is inconsistent with the observations.")
    if freshness == "fresh" and any(row["stale"] for row in by_date.values()):
        raise PreparationError("Fresh retrieval metadata cannot contain stale observations.")
    calendar = [first + timedelta(days=index) for index in range(expected)]
    missing = [day for day in calendar if day not in by_date]
    values = [by_date[day]["views"] for day in sorted(by_date)]
    coverage = "empty" if actual == 0 else "complete" if actual == expected else "partial"
    for name, value in (("observation_count", actual), ("requested_days", expected), ("coverage", coverage)):
        if name in captured and captured[name] != value:
            raise PreparationError(f"Captured {name} is inconsistent with the observations.")
    if retrieval_status == "complete" and (coverage != "complete" or freshness != "fresh"):
        raise PreparationError("A complete retrieval must have complete, fresh coverage.")
    observed_segments = segments(list(by_date))
    # max returns the first chronological segment in a tie.
    longest = max(observed_segments, key=lambda item: item["count"]) if observed_segments else None
    all_zero = all(value == 0 for value in values) if values else None
    constant = len(set(values)) == 1 if values else None
    warnings = deepcopy(captured.get("warnings", []))
    if not isinstance(warnings, list) or any(not isinstance(item, dict) or not isinstance(item.get("code"), str)
            or not isinstance(item.get("message"), str) for item in warnings):
        raise PreparationError("Warnings must have machine-readable codes and messages.")
    existing_codes = {item["code"] for item in warnings}
    for code, message in (
        ("delayed_publication", "Recent dates may not yet be published. Missing dates do not establish an article's creation date."),
        ("title_history", "This dataset uses one exact article title. Previous titles and separately counted redirects are not combined; a title change has not been inferred."),
    ):
        if code not in existing_codes:
            warnings.append({**reason(code, message), "ranges": []})
    limitations = []
    if missing:
        limitations.append(reason("missing_days", "Gaps remain null. Later methods must explicitly account for incomplete daily coverage."))
    if all_zero:
        limitations.append(reason("all_zero", "Every observed value is zero. This is valid data, but provides no observed count variation."))
    elif constant:
        limitations.append(reason("constant_series", "Observed values are constant. This is valid data, but provides no observed count variation."))
    if freshness == "stale":
        limitations.append(reason("stale_observations", "Freshness is frozen at capture; stale values require caution independently of date coverage."))
    prepared = [{"date": day.isoformat(), "views": by_date[day]["views"] if day in by_date else None,
                 "missing": day not in by_date} for day in calendar]
    content = {"policy_version": POLICY_VERSION,
               "source": {key: source[key] for key in SOURCE_DIMENSIONS},
               "requested_range": {"start": first.isoformat(), "end": last.isoformat()},
               "observations": prepared}
    content_hash = hashlib.sha256(canonical_json(content).encode("utf-8")).hexdigest()
    result = {
        "policy_version": POLICY_VERSION, "content_hash": content_hash,
        "source": deepcopy(source), "requested_range": content["requested_range"], "observations": prepared,
        "quality": {
            "status": coverage, "requested_start": first.isoformat(), "requested_end": last.isoformat(),
            "first_observed_date": min(by_date).isoformat() if actual else None,
            "last_observed_date": max(by_date).isoformat() if actual else None,
            "expected_count": expected, "observed_count": actual, "missing_count": len(missing),
            "missing_ranges": [{"start": item["start"], "end": item["end"]} for item in segments(missing)],
            "coverage_percentage": round(actual * 100 / expected, 2),
            "coverage_denominator": "All UTC calendar days in the inclusive requested range",
            "longest_observed_segment": longest, "all_zero": all_zero, "constant": constant,
            "retrieval_status": retrieval_status, "freshness": freshness,
        },
        "readiness": {
            "observation_preview": {"available": actual > 0, "reasons": [reason(
                "observations_available" if actual else "no_observations",
                "Valid observations are available for preview." if actual else "No observed values are available; calendar rows are missing.")]},
            "complete_daily_series": {"available": actual == expected, "reasons": [reason(
                "complete_calendar" if actual == expected else "missing_days",
                "Every requested day has an observation; freshness must be considered separately." if actual == expected
                else "At least one requested day has no observation.")]},
            "usable_contiguous_coverage": observed_segments,
            "limitations": limitations,
            "scope": "These are data-availability checks only. Forecasting and model-specific eligibility are not assessed.",
        },
        "warnings": warnings,
        "provenance": {"retrieval": deepcopy(captured["retrieval"]), "freshness": freshness,
            "retrieval_status": retrieval_status, "origin": captured.get("origin"),
            "observations": [by_date[day] for day in sorted(by_date)]},
    }
    canonical_json(result)
    return result
