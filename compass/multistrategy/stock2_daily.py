"""Build an independent daily Stock2 snapshot from the shared raw market database."""

import argparse
from datetime import date, datetime, timezone
from pathlib import Path
import gzip
import json
import math
import os
import re
import tempfile
from zoneinfo import ZoneInfo

from compass.multistrategy import market_session
from compass.multistrategy.replay import stock2


def zero_volume_placeholder(row):
    return (
        row["volume"] == 0
        and row["open"] == row["high"] == row["low"] == 0
        and row["close"] is not None
        and row["close"] > 0
    )


ZONE = ZoneInfo("Asia/Shanghai")


def select_forward(code, bars, daily):
    """Reproduce both discovery branches using only bars through the signal close."""
    op = float(bars[-1]["open"])
    close = float(bars[-1]["close"])
    ma5 = round(sum(float(r["close"]) for r in bars[-5:]) / 5, 6)
    rule = None
    if daily["sell"] == 0:
        if daily["buy"] > 0:
            rule = "buy"
        elif daily["buy"] == 0 and close > max(op, ma5) and len(bars) >= 110:
            for offset in range(1, 11):
                past = bars[:-offset]
                if stock2(code, past, str(past[-1]["date"]))["sell"] <= 0:
                    break
            else:
                rule = "sell_streak_reversal"
    return dict(
        rule=rule, reference=max(op, ma5), close=close, ma5=ma5, buy=daily["buy"]
    )


def freeze_forward(target, batch):
    """Publish once, accepting an identical retry with a different capture timestamp."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        staged = Path(tmp) / "batch.gz"
        write_batch(staged, batch)
        try:
            os.link(staged, target)
        except FileExistsError:
            with gzip.open(target, "rt") as f:
                existing = json.load(f)
            if dict(existing, observed_at=batch["observed_at"]) != batch:
                raise ValueError("Conflicting frozen Stock2 batch")


def build(conn, day, output, codes=None, *, forward=False, reference=None):
    import pymysql

    if forward and (
        codes is not None
        or day != datetime.now(ZONE).date().isoformat()
        or datetime.now(ZONE).weekday() >= 5
        or datetime.now(ZONE).hour < 15
    ):
        raise ValueError(
            "Forward selection requires the current post-close full universe"
        )
    exceptions = {}
    result = {}
    rows = {}
    with conn.cursor(pymysql.cursors.DictCursor) as cursor:
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        if codes is None:
            cursor.execute(
                "SELECT DISTINCT code FROM dic_stock WHERE status=0 ORDER BY code"
            )
            codes = [str(row["code"]) for row in cursor.fetchall()]
        if (
            not codes
            or len(set(codes)) != len(codes)
            or not all(re.fullmatch(r"[0-9]{6}", c) for c in codes)
        ):
            raise ValueError("Invalid Stock2 universe")
        for code in sorted(codes):
            cursor.execute(
                """SELECT date,stock_code,open,high,low,close,volume,turnover_rate
                FROM stock_data_daily WHERE stock_code=%s AND date BETWEEN '2024-01-01' AND %s
                ORDER BY date,id""",
                (code, day),
            )
            history = {}
            for bar in cursor.fetchall():
                stamp = str(bar["date"])
                if stamp in history and history[stamp] != bar:
                    raise ValueError(f"Conflicting bars for {code} on {stamp}")
                history[stamp] = bar
            excluded = [d for d, row in history.items() if zero_volume_placeholder(row)]
            for excluded_day in excluded:
                del history[excluded_day]
            if reference and day not in history:
                event = market_session.exclusion(reference, code, max(history, default=None))
                if event:
                    exceptions[code] = event
                    continue
            if day not in history or len(history) < 100:
                result[code] = {
                    "status": (
                        "missing_bar" if day not in history else "insufficient_history"
                    ),
                    "excluded_zero_volume_dates": excluded,
                }
                continue
            try:
                for row in history.values():
                    op, hi, lo, cl, vol, turn = (
                        float(row[k])
                        for k in (
                            "open",
                            "high",
                            "low",
                            "close",
                            "volume",
                            "turnover_rate",
                        )
                    )
                    if (
                        not all(math.isfinite(v) for v in (op, hi, lo, cl, vol, turn))
                        or not 0 < lo <= min(op, cl) <= max(op, cl) <= hi
                        or min(vol, turn) < 0
                    ):
                        raise ValueError("Invalid raw bar")
                result[code] = dict(
                    status="computed",
                    excluded_zero_volume_dates=excluded,
                    **stock2(code, list(history.values()), day),
                )
                if forward:
                    rows[code] = select_forward(
                        code, list(history.values()), result[code]
                    )
            except (ValueError, ArithmeticError, TypeError, IndexError) as exc:
                result[code] = dict(
                    status="calculation_error", error=type(exc).__name__
                )
    conn.rollback()
    ready = sum(r["status"] == "computed" for r in result.values())
    data = dict(
        strategy="stock2",
        account="stock2-001",
        as_of=day,
        computed=ready,
        expected=len(result),
        complete=ready == len(result),
        execution="disabled",
        observed_at=datetime.now(timezone.utc).isoformat(),
        results=result,
        candidates=[
            code
            for code, r in result.items()
            if r["status"] == "computed" and r["buy"] > 0 and r["sell"] == 0
        ],
    )
    if reference:
        data.update(universe_size=len(codes), coverage_exclusions=exceptions,
                    market_session=reference["as_of"])
    if forward:
        data["candidates"] = sorted(
            (code for code, row in rows.items() if row["rule"]),
            key=lambda code: (-rows[code]["buy"], code),
        )
        if data["complete"]:
            observed = datetime.fromisoformat(data["observed_at"]).astimezone(ZONE)
            if observed.date().isoformat() != day:
                raise ValueError("Forward snapshot crossed the session date")
            batch = dict(
                version="stock2-forward-v1",
                usage="forward",
                rows=rows,
                **{k: v for k, v in data.items() if k not in ("results", "execution")},
            )
            freeze_forward(output / "forward" / (day + ".json.gz"), batch)
    summary = {k: v for k, v in data.items() if k != "results"}
    missing = {}
    for code, row in result.items():
        if row["status"] != "computed":
            missing.setdefault(row["status"], []).append(code)
    summary["coverage_gaps"] = missing
    write_batch(output / (day + ".json.gz"), data)
    write_batch(output / "summary" / (day + ".json.gz"), summary)
    return {k: v for k, v in summary.items() if k not in ("coverage_gaps", "candidates")}


def write_batch(target, data):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
        name = f.name
    try:
        with gzip.open(name, "wt", encoding="utf-8") as f:
            json.dump(data, f, allow_nan=False, ensure_ascii=False, default=str)
        os.chmod(name, 0o644)
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)


if __name__ == "__main__":
    import pymysql
    from scripts.pipeline_config import (
        DB_HOST,
        DB_PORT,
        DB_USER,
        DB_PASSWORD,
        DB_DATABASE,
    )

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--day", type=date.fromisoformat, default=date.today())
    parser.add_argument("--forward", action="store_true")
    parser.add_argument("--market-sessions", type=Path)
    parser.add_argument("--codes", nargs="+")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    with pymysql.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_DATABASE,
    ) as conn:
        print(
            json.dumps(
                build(
                    conn,
                    args.day.isoformat(),
                    args.output,
                    args.codes,
                    forward=args.forward,
                    reference=market_session.read(args.market_sessions, args.day.isoformat()) if args.market_sessions else None,
                )
            )
        )
