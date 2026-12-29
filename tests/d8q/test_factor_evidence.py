from datetime import date, timedelta, datetime

import pytest

from research.factor_evidence import snapshot

DAYS = [
    (date(2026, 1, 5) + timedelta(days=i)).isoformat()
    for i in range(32)
    if (date(2026, 1, 5) + timedelta(days=i)).weekday() < 5
]
DAY = DAYS[20]
CUTOFF = datetime.fromisoformat(DAY + "T16:00:00+08:00")


def bars():
    return [
        dict(
            code="000001",
            day=s,
            open=10,
            high=12 if i < 16 else 11,
            low=10,
            close=10,
            vol=200 if i == 20 else 100,
            change=0,
            available_at=s + "T15:30:00+08:00",
        )
        for i, s in enumerate(DAYS)
    ]


def run(rows, cutoff=CUTOFF, sessions=DAYS):
    return snapshot("000001", DAY, sessions, rows, source="fixture", cutoff=cutoff)


def test_window_alignment_and_identity():
    r = bars()
    r[0]["high"] = 99
    a = run(r)
    assert a["values"] == pytest.approx(
        dict(range20=0.2, amplitude20=0.175, contraction=0.5, volume_ratio=2)
    )
    assert not a["reason"]
    r[21]["vol"] = 999999
    assert run(r[::-1] + [dict(r[3], code="000002")]) == a
    r[2]["vol"] = 120
    assert run(r)["snapshot_id"] != a["snapshot_id"]
    assert run(r, None)["mode"] == "reconstructed"


@pytest.mark.parametrize(
    "change,reason",
    [
        (dict(vol=0), "invalid_bar"),
        (dict(close="NaN"), "invalid_bar"),
        (dict(change=2), "price_discontinuity"),
        (dict(available_at=None), "unknown_availability"),
        (dict(available_at=DAY + "T16:00:01+08:00"), "late_bar"),
        (dict(available_at=DAY + "T14:00:00+08:00"), "invalid_availability"),
    ],
)
def test_quality(change, reason):
    r = bars()
    r[20].update(change)
    a = run(r)
    assert a["reason"] == reason and not a["values"]


def test_gaps_and_time():
    r = bars()
    assert run(r[1:])["reason"] == "missing_bar"
    assert run(r + r[:1])["reason"] == "duplicate_bar"
    assert run(r, sessions=DAYS[1:])["reason"] == "short_history"
    assert run(r, sessions=DAYS[:20])["reason"] == "not_session"
    with pytest.raises(ValueError):
        run(r, sessions=DAYS[::-1])
    with pytest.raises(ValueError):
        run(r, cutoff=CUTOFF - timedelta(hours=2))
    with pytest.raises(ValueError):
        run(r, cutoff=CUTOFF.replace(tzinfo=None))
    a = run([dict(x, high=10) for x in r])
    assert a["reason"] == "flat_baseline" and a["values"]["contraction"] is None
