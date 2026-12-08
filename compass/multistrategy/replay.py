"""Replay a frozen research export. Publish each strategy run as an immutable JSON document."""

import argparse
from collections import defaultdict
from datetime import date
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile


def publish(root, kind, data):
    payload = json.dumps(
        data, ensure_ascii=False, sort_keys=True, allow_nan=False, default=str
    ).encode()
    identity = hashlib.sha256(payload).hexdigest()
    directory = root / kind
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
        tmp.write(payload)
    try:
        try:
            os.link(tmp.name, directory / (identity + ".json"))
        except FileExistsError:
            if (directory / (identity + ".json")).read_bytes() != payload:
                raise ValueError("Conflicting research artifact")
    finally:
        os.unlink(tmp.name)
    return identity


def stock2(code, bars, day):
    from scripts.pipeline_db import calc_indicators
    import pandas as pd
    from compass.multistrategy.indicators import summarize_json
    from stockdata.stock2_rules import buy_advice_v2

    frame = pd.DataFrame(bars)
    frame["date"] = pd.to_datetime(frame["date"]).dt.date
    for col in ("open", "high", "low", "close", "volume", "turnover_rate"):
        frame[col] = pd.to_numeric(frame[col], errors="raise")
    calculated = calc_indicators(frame)
    if calculated is None:
        raise ValueError(f"Indicator calculation failed for {code}")
    evidence = summarize_json(code, day.replace("-", ""), calculated)
    buy, sell, advice = buy_advice_v2(evidence)
    return dict(
        buy=buy, sell=sell, advice=json.loads(advice), indicators=json.loads(evidence)
    )


def chanlun(code, bars, day):
    from chanlun.engine.czsc_adapter import build_czsc, valid_pivots
    from chanlun.engine.czsc_buysell import detect_all_buys, detect_all_sells

    rows = [
        dict(
            dt=r["date"],
            **{k: float(r[k]) for k in ("open", "high", "low", "close", "volume")},
        )
        for r in bars
    ]
    bis = build_czsc(code, rows).bi_list
    pivots = valid_pivots(bis)
    closes = [r["close"] for r in rows]
    return dict(
        buys=detect_all_buys(bis, pivots, closes),
        sells=detect_all_sells(bis, pivots, closes),
    )


def run(path, root, day, strategy):
    date.fromisoformat(day)
    raw = defaultdict(dict)
    history = []
    benchmark = None
    events = defaultdict(list)
    digest = hashlib.sha256()
    complete = False
    with gzip.open(path, "rb") as stream:
        for line in stream:
            item = json.loads(line)
            kind = item["kind"]
            if kind != "chanlun":
                digest.update(line)
            if complete:
                raise ValueError("Unexpected rows after completion")
            if kind == "manifest":
                manifest = item
            elif kind == "complete":
                complete = True
            elif kind == "bars":
                row = item["row"]
                if row["date"] <= day:
                    raw[row["stock_code"]][row["date"]] = row
            elif kind == "index" and item["row"]["date"] == day:
                benchmark = item["row"]
            elif kind == "events":
                row = item["row"]
                if row["date"] <= day:
                    events[row["stock_code"]].append(row)
            elif kind == "chanlun" and strategy == "chanlun":
                row = item["row"]
                if str(row["created_at"])[:10] == day and row["profile"] == "default":
                    history.append(row)
    if not complete or not manifest["start"] <= day <= manifest["end"]:
        raise ValueError("Incomplete snapshot or date outside coverage")
    snapshot = digest.hexdigest()
    result = {}
    for code, dates in sorted(raw.items()):
        bars = [dates[d] for d in sorted(dates)]
        if day not in dates or len(bars) < 100:
            result[code] = {"status": "missing_data"}
            continue
        value = {"stock2": stock2, "chanlun": chanlun}[strategy](code, bars, day)
        result[code] = dict(status="computed", **value)
    metadata = dict(
        snapshot_id=snapshot,
        as_of=day,
        observed_at=manifest["observed_at"],
        universe=manifest["codes"],
        usage="historical_research",
        strategy=strategy,
        version="1",
    )
    return publish(
        root,
        strategy,
        dict(
            **metadata,
            results=result,
            events=events,
            benchmark=benchmark,
            confirmed_signals=history if strategy == "chanlun" else [],
        ),
    )


def select(root, strategy, run_id):
    """Publish candidates from exactly one immutable strategy run."""
    if strategy not in ("chanlun", "stock2"):
        raise ValueError("Unknown strategy")
    if len(run_id) != 64 or any(c not in "0123456789abcdef" for c in run_id):
        raise ValueError("Invalid run identifier")
    payload = (root / strategy / (run_id + ".json")).read_bytes()
    if hashlib.sha256(payload).hexdigest() != run_id:
        raise ValueError("Run digest mismatch")
    result = json.loads(payload)
    if result["strategy"] != strategy or result["usage"] != "historical_research":
        raise ValueError("Wrong strategy run")

    if strategy == "stock2":
        if result.get("confirmed_signals"):
            raise ValueError("Unexpected external signals in Stock2 evidence")
        candidates = [
            dict(code=code, buy=row["buy"], sell=row["sell"])
            for code, row in sorted(result["results"].items())
            if row["status"] == "computed" and row["buy"] > 0 and row["sell"] == 0
        ]
    else:
        candidates = [
            dict(
                code=row["code"],
                signal_id=row["id"],
                signal_type=row["type"],
                signal_date=str(row["signal_date"]),
                formula_version=row.get("formula_version"),
                entry_price=row.get("entry_price") or row["price"],
                score=(
                    row["base_score"]
                    if row.get("base_score") is not None
                    else row["score"]
                ),
            )
            for row in result["confirmed_signals"]
            if row["type"].startswith("buy")
        ]
        candidates.sort(
            key=lambda row: (-float(row["score"]), row["code"], row["signal_id"])
        )
    return publish(
        root,
        f"{strategy}/selections",
        dict(
            kind="independent_selection",
            strategy=strategy,
            run_id=run_id,
            selection_version="1",
            snapshot_id=result["snapshot_id"],
            as_of=result["as_of"],
            observed_at=result["observed_at"],
            usage=result["usage"],
            candidates=candidates,
            missing_data=[
                code
                for code, row in sorted(result["results"].items())
                if row["status"] == "missing_data"
            ],
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("root", type=Path)
    p.add_argument("day")
    p.add_argument("strategy", choices=["chanlun", "stock2"])
    args = p.parse_args()
    print(run(args.archive, args.root, args.day, args.strategy))
