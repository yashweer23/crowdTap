"""Descriptive analytics over a prepared immutable daily calendar; no I/O."""
from copy import deepcopy
from datetime import timedelta
import json
from statistics import mean, median, pstdev

from app.analytics.preparation import PreparationError, daily_date

ANALYTICS_VERSION = "descriptive-v1"
SUPPORTED_POLICY = "daily-calendar-v1"


class AnalyticsError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def invalid() -> AnalyticsError:
    return AnalyticsError("invalid_dataset_format", "The saved dataset does not match the supported daily-calendar format.")


def reason(code: str, message: str) -> dict:
    return {"code": code, "message": message}


def trailing(values: list[int | None], index: int, window: int) -> tuple[float | None, str | None]:
    if index + 1 < window:
        return None, "insufficient_history"
    period = values[index - window + 1:index + 1]
    if any(value is None for value in period):
        return None, "missing_days"
    return mean(period), None


def growth(values: list[int | None], end, window: int) -> dict:
    current_start = end - timedelta(days=window - 1)
    previous_end = current_start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=window - 1)
    result = {
        "window_days": window,
        "current_range": {"start": current_start.isoformat(), "end": end.isoformat()},
        "previous_range": {"start": previous_start.isoformat(), "end": previous_end.isoformat()},
        "available": False, "current_total": None, "previous_total": None,
        "absolute_change": None, "percentage_change": None, "reason": None,
    }
    if len(values) < window * 2:
        result["reason"] = reason("insufficient_history", f"Requires {window * 2} calendar days inside this snapshot.")
        return result
    current, previous = values[-window:], values[-2 * window:-window]
    if any(value is None for value in current + previous):
        result["reason"] = reason("missing_days", "Both periods must contain an observation for every day. The comparison is not shifted backwards.")
        return result
    current_total, previous_total = sum(current), sum(previous)
    change = current_total - previous_total
    result.update(available=True, current_total=current_total, previous_total=previous_total, absolute_change=change)
    if previous_total == 0:
        result["reason"] = reason("zero_baseline", "Percentage growth is undefined because the previous-period total is zero; absolute change is available.")
    else:
        result["percentage_change"] = 100 * change / previous_total
    return result


def read_calendar(payload: dict):
    if not isinstance(payload, dict) or payload.get("policy_version") != SUPPORTED_POLICY:
        raise AnalyticsError("unsupported_dataset_policy", "Explorer supports daily-calendar-v1 snapshots only. This snapshot requires a supported preparation policy.")
    rows, quality, requested = payload.get("observations"), payload.get("quality"), payload.get("requested_range")
    if not isinstance(rows, list) or not isinstance(quality, dict) or not isinstance(requested, dict):
        raise invalid()
    try:
        start, end = daily_date(requested.get("start")), daily_date(requested.get("end"))
    except PreparationError:
        raise invalid() from None
    length = (end - start).days + 1
    if not 1 <= length <= 1096 or len(rows) != length:
        raise invalid()
    # Check the prepared contract without re-preparing, repairing or changing quality.
    values = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or row.get("date") != (start + timedelta(days=index)).isoformat():
            raise invalid()
        missing, value = row.get("missing"), row.get("views")
        if type(missing) is not bool or (missing and value is not None):
            raise invalid()
        if not missing and (type(value) is not int or not 0 <= value <= 2**63 - 1):
            raise invalid()
        values.append(value)
    observed = [value for value in values if value is not None]
    count = len(observed)
    coverage = "empty" if not count else "complete" if count == length else "partial"
    if (quality.get("observed_count") != count or quality.get("expected_count") != length
            or quality.get("status") != coverage):
        raise invalid()
    return start, end, values


def describe_dataset(payload: dict) -> dict:
    _, end, values = read_calendar(payload)
    rows = payload["observations"]
    length = len(values)
    observed = [value for value in values if value is not None]
    count = len(observed)
    summary_reason = None if count else reason("no_observations", "No observed daily values are available in this snapshot.")
    peak = max(observed) if count else None
    peak_dates = [row["date"] for row in rows if row["views"] == peak and not row["missing"]] if count else []
    metrics = {
        "observed_days": count, "requested_days": length,
        "total_observed_views": sum(observed) if count else None,
        "mean_observed_daily_views": mean(observed) if count else None,
        "median_observed_daily_views": median(observed) if count else None,
        "peak_views": peak, "peak_date": peak_dates[0] if peak_dates else None,
        "tied_peak_count": len(peak_dates) if peak_dates else None,
        "daily_variability": pstdev(observed) if count else None,
        "availability_reason": summary_reason,
    }
    series = []
    for index, row in enumerate(rows):
        average7, reason7 = trailing(values, index, 7)
        average30, reason30 = trailing(values, index, 30)
        series.append({"date": row["date"], "views": row["views"],
            "moving_average_7": average7, "moving_average_30": average30,
            "moving_average_7_reason": reason7, "moving_average_30_reason": reason30})
    warnings = deepcopy(payload.get("warnings", []))
    if not isinstance(warnings, list):
        raise invalid()
    if count < length:
        warnings.append({**reason("observed_only", "Observed pageviews and summary metrics exclude missing days. Peak information describes observed days only."), "ranges": []})
    result = {
        "analytics_version": ANALYTICS_VERSION, "metrics": metrics, "series": series,
        "growth": [growth(values, end, window) for window in (7, 30)],
        "moving_average_availability": {
            "insufficient_history": "The full trailing calendar window must lie inside the snapshot.",
            "missing_days": "Every day in the trailing calendar window must be observed.",
        },
        "warnings": warnings,
    }
    # Inputs are bounded nonnegative int64 counts; computations remain finite.
    json.dumps(result, allow_nan=False)
    return result
