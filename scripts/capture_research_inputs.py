"""Export existing market data for offline research from a read-only MySQL transaction."""

import argparse
import gzip
import json
import sys
from datetime import date, datetime, timezone


def capture(db, start, end, codes, output):
    queries = {
        "bars": (
            "stock_data_daily",
            "date",
            "stock_code",
            "id,stock_code,date,open,high,low,close,volume,turnover,amplitude,change_percentage,change_amount,turnover_rate",
        ),
        "events": (
            "stock_events",
            "date",
            "stock_code",
            "stock_code,date,event_type,event_detail",
        ),
        "index": (
            "index_daily",
            "date",
            "stock_code",
            "stock_code,date,open,high,low,close,volume",
        ),
        "chanlun": ("czsc_signal_history", "created_at", "code", "*"),
    }
    import pymysql

    with db.cursor(pymysql.cursors.SSDictCursor) as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        c.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        observed = datetime.now(timezone.utc).isoformat()

        def emit(row):
            output.write(
                (json.dumps(row, default=str, ensure_ascii=False) + "\n").encode()
            )

        emit(
            dict(
                kind="manifest",
                start=start,
                end=end,
                observed_at=observed,
                price_basis="legacy stored daily series",
                volume_unit="lot",
                codes=codes,
            )
        )
        for kind, (table, day, code, fields) in queries.items():
            params = [start, end]
            sql = f"SELECT {fields} FROM {table} WHERE {day}>=%s AND {day}<DATE_ADD(%s, INTERVAL 1 DAY)"
            if codes and kind != "index":
                sql += f" AND {code} IN %s"
                params.append(tuple(codes))
            if kind == "index":
                sql += " AND stock_code='000300'"
            c.execute(
                sql + f" ORDER BY {code},{day}" + (",id" if kind == "bars" else ""),
                params,
            )
            for row in c:
                emit(dict(kind=kind, row=row))
        emit(dict(kind="complete"))
    db.rollback()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2024, 1, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date.today())
    parser.add_argument("--codes", nargs="*")
    args = parser.parse_args()
    import pymysql
    from chanlun.strategy.czsc_scan import DB

    with pymysql.connect(**DB) as db, gzip.GzipFile(
        fileobj=sys.stdout.buffer, mode="wb"
    ) as output:
        capture(db, args.start, args.end, args.codes, output)
