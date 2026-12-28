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


def test_forward_uses_only_earlier_advice_for_reversal(monkeypatch):
    from datetime import date, timedelta

    bars = [
        dict(date=date(2026, 1, 2) + timedelta(days=i), open=10, close=10)
        for i in range(110)
    ]
    bars[-1].update(close=11)
    previous_days = []

    def past(code, prefix, day):
        assert day == str(prefix[-1]["date"]) and day < str(bars[-1]["date"])
        previous_days.append(day)
        return {"sell": 1}

    monkeypatch.setattr(stock2_daily, "stock2", past)
    result = stock2_daily.select_forward("600001", bars, dict(buy=0, sell=0))
    assert result == dict(
        rule="sell_streak_reversal", reference=10.2, close=11, ma5=10.2, buy=0
    )
    assert previous_days == [str(r["date"]) for r in reversed(bars[-11:-1])]
    monkeypatch.setattr(stock2_daily, "stock2", lambda *args: {"sell": 0})
    assert (
        stock2_daily.select_forward("600001", bars, dict(buy=0, sell=0))["rule"] is None
    )
    assert (
        stock2_daily.select_forward("600001", bars, dict(buy=1, sell=0))["rule"]
        == "buy"
    )


def test_forward_delivery_from_real_indicator_calculation(tmp_path, monkeypatch):
    from datetime import date, datetime, timedelta
    import math
    import pytest

    day = date(2026, 12, 10)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat("2026-12-10T22:00:00+08:00").astimezone(tz)

    monkeypatch.setattr(stock2_daily, "datetime", Clock)
    rows = []
    for n in range(140):
        price = round(11 + 0.01 * n + math.sin(n / 8), 2)
        rows.append(
            dict(
                date=day - timedelta(days=139 - n),
                open=price - 0.1,
                low=price - 0.2,
                high=price + 0.15,
                close=price,
                volume=120000 + n * 100,
                turnover_rate=1.2,
                stock_code="600001",
            )
        )
    raw = Snapshot(["600001"], {"600001": rows, str(day): [{"date": day}]})
    stock2_daily.build(raw, str(day), tmp_path, forward=True)
    file = tmp_path / "forward" / (str(day) + ".json.gz")
    with gzip.open(file, "rt") as f:
        frozen = json.load(f)
    assert frozen["complete"] and frozen["rows"]["600001"]["close"] == rows[-1]["close"]
    original = file.read_bytes()
    stock2_daily.freeze_forward(
        file, dict(frozen, observed_at="2026-12-10T23:00:00+08:00")
    )
    assert file.read_bytes() == original
    with pytest.raises(ValueError, match="Conflicting"):
        stock2_daily.freeze_forward(file, dict(frozen, candidates=["bad"]))
    with pytest.raises(ValueError, match="full universe"):
        stock2_daily.build(raw, str(day), tmp_path, codes=["600001"], forward=True)


def test_dated_exception_requires_event_after_last_trade():
    from compass.multistrategy.market_session import exclusion
    event = dict(status="delisted", effective="2026-12-09")
    session = dict(excluded={"600001": event})
    assert exclusion(session, "600001", "2026-12-08") == event
    assert exclusion(session, "600001", "2026-12-10") is None
    assert exclusion(session, "600001", None) is None
    assert exclusion(session, "600002", "2026-12-08") is None
