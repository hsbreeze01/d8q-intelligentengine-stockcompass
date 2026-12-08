import gzip
import json
from contextlib import nullcontext

from compass.multistrategy import stock2_daily


class Snapshot:
    def __init__(self, codes, rows):
        self.codes = codes
        self.rows = rows

    def cursor(self, kind):
        return nullcontext(self)

    def execute(self, query, args=None):
        self.code = args[0] if args else None

    def fetchall(self):
        return (
            self.rows.get(self.code, [])
            if self.code
            else [{"code": c} for c in self.codes]
        )

    def rollback(self):
        pass


def test_daily_publishes_missing_coverage_and_separate_summary(tmp_path):
    day = "2026-12-07"
    result = stock2_daily.build(Snapshot(["002361"], {}), day, tmp_path)
    assert result["computed"] == 0 and result["expected"] == 1
    assert result["execution"] == "disabled" and not result["complete"]
    with gzip.open(tmp_path / (day + ".json.gz"), "rt") as f:
        assert json.load(f)["results"] == {
            "002361": {"status": "missing_bar", "excluded_zero_volume_dates": []}
        }
    with gzip.open(tmp_path / "summary" / (day + ".json.gz"), "rt") as f:
        summary = json.load(f)
        assert summary["candidates"] == [] and "results" not in summary


def test_flat_zero_volume_placeholder_requires_zero_ohl_and_a_carried_close():
    row = dict(open=0, high=0, low=0, close=19.9, volume=0)
    assert stock2_daily.zero_volume_placeholder(row)
    assert not stock2_daily.zero_volume_placeholder(dict(row, volume=111))
    assert not stock2_daily.zero_volume_placeholder(dict(row, high=20.0))
