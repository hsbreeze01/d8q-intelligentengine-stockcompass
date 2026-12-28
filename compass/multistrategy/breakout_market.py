"""Build a forward breakout batch from a consistent snapshot of the shared market database."""

import argparse
import csv
from datetime import datetime, timedelta
from decimal import Decimal
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import market_session
from .breakout_daily import ZONE, build


def export(conn, target, day, reference=None):
    """Keep consecutive comparable bars after the latest change in price basis per symbol."""
    import pymysql

    with conn.cursor() as cursor:
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        cursor.execute(
            "SELECT DISTINCT code FROM dic_stock WHERE status=0 ORDER BY code"
        )
        universe = {
            c for (c,) in cursor.fetchall() if c.startswith(("00", "30", "60", "68"))
        }
        cursor.execute(
            "SELECT DISTINCT date FROM index_daily WHERE stock_code='000300' AND date<=%s ORDER BY date DESC LIMIT 2",
            (day,),
        )
        sessions = [str(r[0]) for r in cursor.fetchall()]
        if reference:
            sessions = [r["day"] for r in reversed(reference["bars"][-2:])]
        if len(sessions) != 2 or sessions[0] != str(day):
            raise ValueError("Current market session has no completed benchmark data")
    last_traded_days = {}
    with (
        conn.cursor(pymysql.cursors.SSCursor) as cursor,
        gzip.open(target, "wt", newline="") as stream,
    ):
        writer = csv.writer(stream)
        writer.writerow(
            ["code", "name", "date", "open", "high", "low", "close", "volume"]
        )
        cursor.execute(
            """SELECT b.stock_code,d.stock_name,b.date,b.open,b.high,b.low,b.close,b.volume,b.change_amount
            FROM stock_data_daily b JOIN dic_stock d ON d.code=b.stock_code AND d.status=0
            WHERE b.date BETWEEN %s AND %s ORDER BY b.stock_code,b.date,b.id""",
            (day - timedelta(days=100), day),
        )
        history = []
        last_code, prev_close, last_row = None, None, None
        for row in cursor:
            code, _, _, _, _, _, close, volume, change = row
            if code not in universe:
                continue
            if code != last_code:
                writer.writerows(history)
                history, prev_close, last_row = [], None, None
                last_code = code
            if last_row is not None and row[2] == last_row[2]:
                if row != last_row:
                    raise ValueError(f"Conflicting source bars for {code} on {row[2]}")
                continue
            last_row = row
            if (
                volume
                and prev_close is not None
                and (
                    change is None
                    or abs(Decimal(str(close)) - Decimal(str(change)) - prev_close)
                    > Decimal(".011")
                )
            ):
                history = []
            if volume:
                last_traded_days[code] = str(row[2])
                prev_close = Decimal(str(close))
            history.append(row[:8])
        writer.writerows(history)
    if reference:
        for code in sorted(universe & reference["excluded"].keys()):
            last = last_traded_days.get(code)
            if last is None:
                with conn.cursor() as lookup:
                    lookup.execute("SELECT MAX(date) FROM stock_data_daily WHERE stock_code=%s AND date<=%s AND volume>0", (code, day))
                    value = lookup.fetchone()[0]
                    last = str(value) if value else None
            if last != str(day) and market_session.exclusion(reference, code, last):
                universe.remove(code)
    conn.rollback()
    return universe, sessions[1]


def run(conn, root, references=None):
    day = datetime.now(ZONE).date()
    with TemporaryDirectory() as folder:
        source = Path(folder) / "shared.csv.gz"
        reference = market_session.read(references, day.isoformat()) if references else None
        universe, previous = export(conn, source, day, reference)
        return build(
            source,
            root,
            day.isoformat(),
            universe,
            forward=True,
            previous_session=previous,
        )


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
    parser.add_argument("root", type=Path)
    parser.add_argument("--market-sessions", type=Path)
    args = parser.parse_args()
    with pymysql.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_DATABASE,
    ) as connection:
        print(run(connection, args.root, args.market_sessions))
