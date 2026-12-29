"""End-of-day evidence from supplied unadjusted bars. No I/O or trade decisions."""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import re
from statistics import mean

CN = timezone(timedelta(hours=8))
VERSION = "daily.structure.v1"
FIELDS = ("open", "high", "low", "close", "vol", "change")
DEFINITIONS = {
    "range20": "max(high,20) / min(low,20) - 1",
    "amplitude20": "mean((high-low)/close,20)",
    "contraction": "mean(amplitude,last 5) / mean(amplitude,prior 15)",
    "volume_ratio": "volume / mean(volume,preceding 20)",
}


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(raw.encode()).hexdigest()


def snapshot(code, day, sessions, bars, *, source, cutoff=None):
    """Use ordered ISO exchange sessions and single-source daily bars.

    Aware cutoff requires per-row available_at. Without it the result is
    explicitly retrospective. Incomplete windows never silently backfill.
    """
    if not re.fullmatch(r"[0-9]{6}", code) or not source:
        raise ValueError("Require six digits and a source identifier")
    close_time = datetime.combine(date.fromisoformat(day), time(15), CN)
    if cutoff is not None and (cutoff.utcoffset() is None or cutoff < close_time):
        raise ValueError("Require an aware cutoff after session close")
    days = [s for s in sessions if s <= day]
    if days != sorted(set(days)) or any(
        date.fromisoformat(s).isoformat() != s for s in days
    ):
        raise ValueError("Expected strictly ordered exchange sessions")
    window = days[-21:]
    rows = [r for r in bars if r["code"] == code and r["day"] in window]
    inputs = [
        {k: str(r.get(k, "")) for k in (*FIELDS, "day", "available_at")} for r in rows
    ]
    meta = dict(
        code=code,
        day=day,
        version=VERSION,
        source=source,
        mode="reconstructed" if cutoff is None else "as_of",
        cutoff=cutoff.astimezone(CN).isoformat() if cutoff else None,
        input_hash=digest(
            [window, sorted(inputs, key=lambda x: json.dumps(x, sort_keys=True))]
        ),
        definition_hash=digest(DEFINITIONS),
    )

    def result(reason, values=None):
        record = dict(**meta, reason=reason, values=values or {})
        return dict(**record, snapshot_id=digest(record))

    if not days or days[-1] != day:
        return result("not_session")
    if len(window) < 21:
        return result("short_history")
    indexed = {r["day"]: r for r in rows}
    if len(indexed) != len(rows):
        return result("duplicate_bar")
    if len(indexed) != 21:
        return result("missing_bar")
    data = []
    for s in window:
        r = indexed[s]
        if cutoff is not None:
            try:
                known = datetime.fromisoformat(r["available_at"])
            except (KeyError, TypeError, ValueError):
                return result("unknown_availability")
            if known.utcoffset() is None or known < datetime.combine(
                date.fromisoformat(s), time(15), CN
            ):
                return result("invalid_availability")
            if known > cutoff:
                return result("late_bar")
        try:
            row = {k: Decimal(str(r[k])) for k in FIELDS}
        except (KeyError, InvalidOperation):
            return result("invalid_bar")
        if not all(v.is_finite() for v in row.values()):
            return result("invalid_bar")
        lo, hi = row["low"], row["high"]
        if not (
            0 < lo <= row["open"] <= hi and lo <= row["close"] <= hi and row["vol"] > 0
        ):
            return result("invalid_bar")
        if data and abs(row["close"] - row["change"] - data[-1]["close"]) > Decimal(
            "0.011"
        ):
            return result("price_discontinuity")
        data.append(row)
    last = data[1:]
    amp = [(r["high"] - r["low"]) / r["close"] for r in last]
    prior = mean(amp[:15])
    values = {
        "range20": max(r["high"] for r in last) / min(r["low"] for r in last) - 1,
        "amplitude20": mean(amp),
        "contraction": mean(amp[15:]) / prior if prior else None,
        "volume_ratio": last[-1]["vol"] / mean(r["vol"] for r in data[:-1]),
    }
    return result(
        None if prior else "flat_baseline",
        {k: float(v) if v is not None else None for k, v in values.items()},
    )
