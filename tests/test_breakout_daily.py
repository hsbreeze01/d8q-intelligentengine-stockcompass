import csv
from datetime import date, timedelta
import json
import pytest
from compass.multistrategy.breakout_daily import build


def test_daily_snapshot_retains_all_discoveries_and_only_selects_on_confirmation(
    tmp_path,
):
    path = tmp_path / "bars.csv"
    days = [str(date(2026, 10, 1) + timedelta(days=i)) for i in range(23)]
    symbols = ["600001", "600002"]
    with path.open("w") as f:
        w = csv.writer(f)
        w.writerow("code name date open high low close volume".split())
        for c in symbols:
            for i, day in enumerate(days):
                values = (
                    (10, 10, 9, 10, 100)
                    if i < 20
                    else (10, 11, 9, 11, 160) if i == 20 else (10, 11, 10, 10, 100)
                )
                if c == symbols[1] and i == 21:
                    values = (10, 10, 9, 9, 100)
                w.writerow([c, c, day, *values])

    def daily(i):
        return json.loads(build(path, tmp_path, days[i], symbols).read_text())

    first = daily(20)
    second = daily(21)
    assert len(first["discoveries"]) == 2 and not first["candidates"]
    assert [r["code"] for r in second["candidates"]] == symbols[:1]
    assert [r["status"] for r in second["resolved"]] == ["confirmed", "invalidated"]
    assert daily(21) == second
    assert not daily(22)["candidates"]
    with pytest.raises(ValueError, match="coverage"):
        build(path, tmp_path, days[22], symbols + ["600003"])


def test_shared_export_restarts_window_at_change_of_price_basis(tmp_path):
    import gzip
    from compass.multistrategy.breakout_market import export

    day = date(2026, 12, 9)

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, args=()):
            self.sql = sql

        def fetchall(self):
            return (
                [("600001",)]
                if "dic_stock" in self.sql
                else [(day,), (date(2026, 12, 8),)]
            )

        def __iter__(self):
            return iter(
                [
                    ("600001", "样本", date(2026, 12, 7), 20, 21, 19, 20, 100, 1),
                    ("600001", "样本", date(2026, 12, 8), 10, 11, 9, 10, 100, 0),
                    ("600001", "样本", day, 10, 12, 10, 11, 150, 1),
                ]
            )

    class Database:
        def cursor(self, *args):
            return Cursor()

        def rollback(self):
            pass

    path = tmp_path / "bars.gz"
    assert export(Database(), path, day) == ({"600001"}, "2026-12-08")
    with gzip.open(path, "rt") as f:
        assert [r["date"] for r in csv.DictReader(f)] == ["2026-12-08", "2026-12-09"]
