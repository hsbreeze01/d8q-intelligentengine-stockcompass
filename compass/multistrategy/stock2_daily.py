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

from compass.multistrategy.replay import stock2


def zero_volume_placeholder(row):
    return (
        row["volume"] == 0
        and row["open"] == row["high"] == row["low"] == 0
        and row["close"] is not None
        and row["close"] > 0
    )


def build(conn, day, output, codes=None):
    import pymysql

    result = {}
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
            history = {str(r["date"]): r for r in cursor.fetchall()}
            excluded = [d for d, row in history.items() if zero_volume_placeholder(row)]
            for excluded_day in excluded:
                del history[excluded_day]
            if day not in history or len(history) < 100:
                result[code] = {
                    "status": "missing_bar"
                    if day not in history
                    else "insufficient_history",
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
    summary = {k: v for k, v in data.items() if k != "results"}
    write_batch(output / (day + ".json.gz"), data)
    write_batch(output / "summary" / (day + ".json.gz"), summary)
    return {k: v for k, v in summary.items() if k != "candidates"}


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
        print(json.dumps(build(conn, args.day.isoformat(), args.output, args.codes)))
