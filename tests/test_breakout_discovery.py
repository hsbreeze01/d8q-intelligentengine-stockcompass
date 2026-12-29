from datetime import date, timedelta
from decimal import Decimal as D

from compass.multistrategy.breakout_discovery import Bar, scan


def test_discovery_boundaries_and_confirmation_use_only_available_sessions():
    days = [str(date(2026, 1, 1) + timedelta(days=i)) for i in range(25)]

    def bar(i, o, h, low, c, v):
        return Bar(days[i], D(o), D(h), D(low), D(c), v)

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


def test_discovery_profiles_are_frozen_and_exported(tmp_path):
    import csv
    from compass.multistrategy.breakout_discovery import write_results

    days = [str(date(2026, 1, 1) + timedelta(days=i)) for i in range(22)]

    def observed(old_low, recent_low):
        prior = [Bar(day, D(110), D(115), D(low), D(110), 100)
                 for day, low in zip(days, [old_low] * 15 + [recent_low] * 5)]
        breakout = Bar(days[20], D(115), D(140), D(100), D(138), 200)
        confirm = Bar(days[21], D(116), D(120), D(115), D(116), 150)
        bars = {"600000": {b.day: b for b in [*prior, breakout, confirm]}}
        return [scan(bars, {"600000": "sample"}, days, days[20], end)[0]
                for end in days[20:]]

    for old, recent, label in [(100, 100, "窄幅且波动收敛"), (100, 105, "窄幅且波动收敛"),
                               (105, 100, "窄幅整理"), (99, 105, "普通突破")]:
        found, confirmed = observed(old, recent)
        assert found.discovery_profile == confirmed.discovery_profile == label
        assert found.amplitude_ratio_5_to_15 == confirmed.amplitude_ratio_5_to_15
        assert (found.status, confirmed.status) == ("观察中", "回踩已确认")
    found, _ = observed(100, 100)
    assert found.prior_range_20 == D("0.15") and found.amplitude_ratio_5_to_15 == 1
    flat = [Bar(day, D(110), D(110), D(110), D(110), 100) for day in days[:20]]
    breakout = Bar(days[20], D(110), D(125), D(110), D(125), 200)
    sample = scan({"600000": {b.day: b for b in [*flat, breakout]}},
                  {"600000": "sample"}, days, days[20], days[20])
    path = tmp_path / "profiles.csv"
    write_results(path, sample)
    with path.open(encoding="utf-8-sig") as stream:
        row = next(csv.DictReader(stream))
    assert row["amplitude_ratio_5_to_15"] == "" and row["discovery_profile"] == "窄幅整理"
