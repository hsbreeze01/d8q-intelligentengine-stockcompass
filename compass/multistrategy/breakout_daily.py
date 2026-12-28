"""Freeze daily breakout discoveries and confirmed candidates from the shared bar export."""

import argparse
import csv
import gzip
import json
import os
import tempfile
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from .breakout_discovery import read_bars, scan

ZONE = ZoneInfo("Asia/Shanghai")
FIRST_SESSION = "2026-12-09"
PROFILES = ("窄幅且波动收敛", "窄幅整理", "普通突破")


def freeze(path, batch):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=path.parent, delete=False, mode="w", encoding="utf-8"
    ) as stream:
        json.dump(batch, stream, ensure_ascii=False, sort_keys=True, allow_nan=False)
    try:
        try:
            os.link(stream.name, path)
        except FileExistsError:
            stored = json.loads(path.read_text())
            if any(stored.get(k) != v for k, v in batch.items() if k != "observed_at"):
                raise ValueError(f"Conflicting frozen batch for {path.stem}")
    finally:
        Path(stream.name).unlink()
    return path


def build(source, root, day, universe, *, forward=False, previous_session=None):
    date.fromisoformat(day)
    now = datetime.now(ZONE)
    if forward and (
        day < FIRST_SESSION or now.date().isoformat() != day or now.time() < time(15)
    ):
        raise ValueError(
            "Forward batches require the current completed Shanghai session"
        )
    mode = "forward" if forward else "research"
    folder = root / "breakout" / mode
    codes = set(universe)
    if not codes or any(
        len(c) != 6 or not c.isdigit() or not c.startswith(("00", "30", "60", "68"))
        for c in codes
    ):
        raise ValueError("Expected a dated universe of Shanghai/Shenzhen A shares")
    stocks, names = read_bars(source, through=day)
    # An explicit zero-volume placeholder accounts for a suspended symbol.
    opener = gzip.open if source.suffix == ".gz" else open
    with opener(source, "rt", encoding="utf-8-sig") as stream:
        coverage = {
            r["code"]
            for r in csv.DictReader(stream)
            if r["date"] == day and int(r["volume"]) == 0
        }
    coverage.update(c for c in codes if day in stocks.get(c, {}))
    if codes - coverage:
        raise ValueError(
            f"Missing session coverage for {len(codes - coverage)} symbols"
        )
    sessions = sorted({d for c in codes for d in stocks.get(c, {}) if d <= day})
    if not sessions or sessions[-1] != day:
        raise ValueError("No traded bars for session")
    if previous_session is not None and (
        len(sessions) < 2 or sessions[-2] != previous_session
    ):
        raise ValueError("Export skips the preceding market session")
    previous = []
    if len(sessions) >= 2:
        prior_path = folder / (sessions[-2] + ".json")
        if prior_path.exists():
            prior = json.loads(prior_path.read_text())
            if (
                prior["strategy"],
                prior["account"],
                prior["as_of"],
                prior["usage"],
                prior["version"],
            ) != ("breakout", "breakout-001", sessions[-2], mode, "1"):
                raise ValueError("Inconsistent previous breakout batch")
            previous = prior["pending"]
        elif any(folder.glob("*.json")) and not (folder / (day + ".json")).exists():
            raise ValueError("Missing preceding frozen session")
    elif forward:
        raise ValueError("Missing market history")
    pending, resolved, confirmed = [], [], []
    closes = {
        c: str(stocks[c][day].close) for c in sorted(codes) if day in stocks.get(c, {})
    }
    for prior in previous:
        row = dict(prior, age=prior["age"] + 1)
        bar = stocks.get(row["code"], {}).get(day) if row["code"] in codes else None
        level = Decimal(row["level"])
        history = stocks.get(row["code"], {})
        origin = history.get(row["discovered"])
        preceding = sorted(d for d in history if d < row["discovered"])[-20:]
        if (
            not origin
            or len(preceding) != 20
            or origin.volume != row["volume"]
            or max(history[d].high for d in preceding) != level
        ):
            reason = "changed_price_or_volume_basis"
        elif not bar:
            reason = "missing_bar"
        elif bar.close < level:
            reason = "invalidated"
        elif level * 98 <= bar.low * 100 <= level * 102 and bar.volume < row["volume"]:
            reason = "confirmed"
            confirmed.append(dict(row, confirm_close=str(bar.close)))
        elif row["age"] >= 3:
            reason = "expired"
        else:
            pending.append(row)
            continue
        resolved.append(dict(row, status=reason))
    new = []
    for s in scan(
        {c: stocks.get(c, {}) for c in sorted(codes)}, names, sessions, day, day
    ):
        new.append(
            dict(
                code=s.code,
                name=s.name,
                discovered=day,
                level=str(s.breakout),
                volume=stocks[s.code][day].volume,
                profile=s.discovery_profile,
                age=0,
            )
        )
    # A code confirmed against multiple levels uses its earliest discovery.
    candidates = {}
    for row in sorted(confirmed, key=lambda r: (r["discovered"], r["code"])):
        candidates.setdefault(row["code"], row)
    selected = sorted(
        candidates.values(),
        key=lambda r: (PROFILES.index(r["profile"]), r["discovered"], r["code"]),
    )
    return freeze(
        folder / (day + ".json"),
        dict(
            strategy="breakout",
            account="breakout-001",
            version="1",
            usage=mode,
            as_of=day,
            previous_session=sessions[-2] if len(sessions) > 1 else None,
            observed_at=now.isoformat(),
            expected=len(codes),
            discoveries=new,
            pending=pending + new,
            resolved=resolved,
            candidates=selected,
            closes=closes,
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bars", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("day")
    parser.add_argument(
        "universe", type=Path, help="Dated universe, one six-digit code per line"
    )
    parser.add_argument("--forward", action="store_true")
    args = parser.parse_args()
    print(
        build(
            args.bars,
            args.root,
            args.day,
            args.universe.read_text().splitlines(),
            forward=args.forward,
        )
    )
