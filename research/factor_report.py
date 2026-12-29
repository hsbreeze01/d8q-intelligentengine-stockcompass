"""Read-only EOD comparison. The caller supplies benchmark sessions and a bar reader."""

from datetime import date, datetime, time
from decimal import Decimal
import json
from pathlib import Path
from statistics import mean
import re

from .factor_evidence import CN, DEFINITIONS, VERSION, digest, snapshot

REPORT_VERSION = "daily.comparison.v1"
METRICS = {
    **DEFINITIONS,
    "amplitude5": "mean((high-low)/close,last 5)",
    "amplitude_prior15": "mean((high-low)/close,prior 15)",
    "amplitude1": "(high-low)/close",
}


class RequestError(ValueError):
    """Invalid user input, never an infrastructure error."""


class NoSession(LookupError):
    """The requested day has no published benchmark session."""


def validate(codes, as_of):
    if (
        not isinstance(codes, list)
        or not 1 <= len(codes) <= 20
        or not all(isinstance(c, str) and re.fullmatch("[0-9]{6}", c) for c in codes)
        or len(set(codes)) != len(codes)
    ):
        raise RequestError("codes must contain 1-20 different six-digit codes")
    if as_of is not None:
        try:
            if date.fromisoformat(as_of).isoformat() != as_of:
                raise ValueError
        except (ValueError, TypeError):
            raise RequestError("as_of must be YYYY-MM-DD") from None


def _session(root, as_of, now):
    paths = sorted(
        p
        for p in Path(root).glob("????-??-??.json")
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", p.stem)
        and p.stem <= now.date().isoformat()
    )
    if not paths:
        raise ValueError("Missing market sessions")
    latest = paths[-1].stem
    if as_of and as_of > latest:
        raise NoSession(latest)
    # The latest reference contains a rolling benchmark calendar. Prefer
    # the dated file for earlier releases, without inventing weekend data.
    path = next((p for p in paths if p.stem == as_of), paths[-1])
    ref = json.loads(path.read_bytes())
    days = [b["day"] for b in ref["bars"]]
    stamp = datetime.fromisoformat(ref["observed_at"])
    if (
        ref["benchmark"] != "SH.000300"
        or ref["as_of"] != path.stem
        or not days
        or days[-1] != path.stem
        or days != sorted(set(days))
        or stamp.utcoffset() is None
        or stamp > now
        or stamp < datetime.combine(date.fromisoformat(path.stem), time(15), CN)
        or any(
            date.fromisoformat(d).weekday() >= 5
            or date.fromisoformat(d).isoformat() != d
            for d in days
        )
    ):
        raise ValueError("Invalid market session")
    day = as_of or latest
    if day not in days:
        raise NoSession(latest)
    window = [d for d in days if d <= day][-22:]
    return (
        latest,
        window,
        dict(
            benchmark=ref["benchmark"],
            session_file_day=path.stem,
            benchmark_observed_at=stamp.isoformat(),
            sessions_hash=digest(window),
        ),
    )


def _point(code, day, days, bars):
    r = snapshot(code, day, days, bars, source="stock_data_daily")
    if r["values"]:
        rows = sorted((b for b in bars if b["day"] <= day), key=lambda b: b["day"])[
            -20:
        ]
        amps = [
            (Decimal(str(b["high"])) - Decimal(str(b["low"])))
            / Decimal(str(b["close"]))
            for b in rows
        ]
        r["values"] = dict(
            r["values"],
            amplitude5=float(mean(amps[-5:])),
            amplitude_prior15=float(mean(amps[:-5])),
            amplitude1=float(amps[-1]),
        )
    # snapshot_id identifies the base four values only.
    r["base_snapshot_id"] = r.pop("snapshot_id")
    return r


def _comparison(code, days, rows):
    bars = [b for b in rows if b["code"] == code and b["day"] in days]
    a = _point(code, days[-1], days, bars)
    b = _point(code, days[-2], days, bars) if len(days) > 1 else None
    now = a["values"]
    before = b["values"] if b else {}
    delta = {
        k: now[k] - before[k]
        if now.get(k) is not None and before.get(k) is not None
        else None
        for k in METRICS
    }

    def position(k):
        x = now.get(k)
        if x is None:
            return None
        return "above" if x > 1 else "below" if x < 1 else "equal"

    status = "unavailable" if not now else "partial" if None in delta.values() else "ok"
    result = dict(
        code=code,
        status=status,
        current=a,
        previous=b,
        delta=delta,
        state=dict(
            volume_vs_prior20=position("volume_ratio"),
            amplitude5_vs_prior15=position("contraction"),
        ),
    )
    result["comparison_id"] = digest([REPORT_VERSION, METRICS, result])
    return result


def report(codes, as_of, root, read_bars):
    """Return one bounded batch. Never substitute another date or a missing stock."""
    validate(codes, as_of)
    now = datetime.now(CN)
    latest, days, calendar = _session(root, as_of, now)
    rows = read_bars(codes, days[0], days[-1])
    return dict(
        version=REPORT_VERSION,
        factor_version=VERSION,
        mode="reconstructed",
        requested_as_of=as_of,
        as_of=days[-1],
        previous_day=days[-2] if len(days) > 1 else None,
        latest_published_session=latest,
        queried_at=now.isoformat(),
        calendar=calendar,
        formulas=METRICS,
        units="decimal ratios; delta = current - previous",
        limitations=[
            "日线历史重建，不能证明当时已可见。交易日取自沪深300收盘批次。",
            "振幅比反映窗口间相对水平。与前一交易日的变化请看 delta.amplitude5。",
        ],
        items=[_comparison(c, days, rows) for c in codes],
    )
