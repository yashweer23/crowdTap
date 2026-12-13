"""Bounded, opportunistic handoff of API-computed results to a report job."""
from collections import OrderedDict
from hashlib import sha256
import json

from app.analytics import anomalies, change_points, comparison, decay, explorer, forecasting, lifecycle

VERSIONS = {
    "explorer": explorer.ANALYTICS_VERSION, "comparison": comparison.VERSION,
    "anomalies": anomalies.VERSION, "change_points": change_points.Policy().version,
    "decay": decay.POLICY.version, "forecasting": forecasting.VERSION, "lifecycle": lifecycle.VERSION,
}
# Weekly adjustment and change-point policy are dependencies of later methods.
DEPENDENCIES = {"change_points": ["anomalies"], "decay": ["anomalies", "lifecycle"],
                "lifecycle": ["anomalies", "change_points"]}
_recent = OrderedDict()
LIMIT = 8_000_000


def fingerprint(name, identities, options):
    versions = [VERSIONS[k] for k in [name, *DEPENDENCIES.get(name, [])]]
    value = [name, versions, [(str(i), h) for i, h in identities], options]
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def remember(name, identities, options, result):
    key = fingerprint(name, identities, options)
    encoded = json.dumps(result, allow_nan=False, separators=(",", ":")).encode()
    if len(encoded) > LIMIT:
        return
    _recent[key] = encoded
    _recent.move_to_end(key)
    while len(_recent) > 16 or sum(map(len, _recent.values())) > LIMIT:
        _recent.popitem(last=False)


def options_for(name, request):
    if name == "forecasting":
        return {"horizon": request.forecast.horizon, "advanced": request.forecast.advanced}
    if name == "decay":
        return {"event_start": request.event_start}
    return {}


def collect(request, identities):
    cached = {}
    for name in request.included:
        if name in ("news", "similarity"):
            continue  # Frozen sections are copied separately from the database.
        key = fingerprint(name, identities, options_for(name, request))
        if key in _recent:
            cached[key] = json.loads(_recent[key])
    return cached

