from datetime import date, timedelta
from decimal import Decimal as D

from compass.multistrategy.breakout_discovery import Bar, scan


def test_discovery_boundaries_and_confirmation_use_only_available_sessions():
    days = [str(date(2026, 1, 1) + timedelta(days=i)) for i in range(25)]

    def bar(i, o, h, l, c, v):
        return Bar(days[i], D(o), D(h), D(l), D(c), v)

    history = {days[i]: bar(i, 9, 10, 8, 9, 100) for i in range(20)}
    signal = bar(
        20, 10, 12, 9, 11, 150
    )  # Both relative-volume and close-location thresholds are inclusive.

    def observed(extra, end):
        rows = {**history, **{b.day: b for b in [signal, *extra]}}
        return scan({"600000": rows}, {"600000": "sample"}, days, days[20], end)

    confirm = bar(21, 11, 12, 10, 11, 140)
    assert observed([confirm], days[20])[0].status == "观察中"
    s = observed([confirm], days[21])[0]
    assert (s.breakout, s.resolution_day, s.status) == (10, days[21], "回踩已确认")
    assert (
        observed(
            [
                bar(21, 10, 11, 9, 9, 99),
                bar(22, 11, 12, 10, 11, 99),
            ],
            days[22],
        )[0].status
        == "收盘跌破突破位"
    )
    assert observed([], days[21])[0].status == "后续日线缺失"
    above = [bar(i, 12, 13, 11, 12, 100) for i in range(21, 24)]
    assert (
        observed(above + [bar(24, 11, 12, 10, 11, 90)], days[24])[0].status
        == "到期未确认"
    )
    signal = bar(20, 10, 10, 10, 10, 200)
    assert not observed([], days[20])
