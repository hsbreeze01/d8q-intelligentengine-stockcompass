import json
from datetime import date, timedelta
import pytest
from research.factor_report import report, RequestError, NoSession


@pytest.fixture
def example(tmp_path):
    days = [
        (date(2025, 1, 6) + timedelta(days=i)).isoformat()
        for i in range(30)
        if i % 7 < 5
    ]
    ref = dict(
        as_of=days[-1],
        bars=[dict(day=s) for s in days],
        benchmark="SH.000300",
        observed_at=days[-1] + "T22:00:00+08:00",
    )
    (tmp_path / (days[-1] + ".json")).write_text(json.dumps(ref))
    rows = [
        dict(
            code="000001",
            day=d,
            high=12 if i < 16 else 11,
            low=10,
            open=10,
            close=10,
            change=0,
            vol=100,
        )
        for i, d in enumerate(days)
    ]
    rows[-1].update(high=11.5, vol=80)
    return rows, days


def test_report(tmp_path, example):
    rows, days = example
    queries = []

    def read(*args):
        queries.append(args)
        return rows

    codes = ["000002", "000001"]
    r = report(codes, None, tmp_path, read)
    assert queries == [(codes, days[0], days[-1])]
    assert r["as_of"] == days[-1] and r["previous_day"] == days[-2]
    missing, a = r["items"]
    assert (
        missing["status"] == "unavailable" and missing["delta"]["volume_ratio"] is None
    )
    assert a["status"] == "ok" and a["state"]["amplitude5_vs_prior15"] == "below"
    assert a["delta"]["amplitude5"] == pytest.approx(0.01)
    assert a["current"]["values"]["volume_ratio"] == pytest.approx(0.8)
    assert a["current"]["mode"] == "reconstructed"
    earlier = report(codes, days[-2], tmp_path, read)["items"][1]
    assert earlier["current"] == a["previous"] and earlier["status"] == "partial"
    rows[-1]["high"] = 99
    assert earlier == report(codes, days[-2], tmp_path, read)["items"][1]
    assert (
        a["comparison_id"]
        != report(codes, None, tmp_path, read)["items"][1]["comparison_id"]
    )


def test_no_substitution(tmp_path, example):
    for d in ["2025-01-11", "2099-01-01"]:
        with pytest.raises(NoSession):
            report(["000001"], d, tmp_path, None)
    path = next(tmp_path.glob("*.json"))
    path.write_text("{}")
    with pytest.raises(KeyError):
        report(["000001"], None, tmp_path, None)


@pytest.mark.parametrize(
    "codes,day",
    [
        ([], None),
        (["000001"] * 2, None),
        (["000001"], "20251228"),
        (["000001"], "2025-02-30"),
        (["000001"], ""),
        (["abc"], None),
        ([f"{i:06d}" for i in range(21)], None),
    ],
)
def test_input(codes, day):
    with pytest.raises(RequestError):
        report(codes, day, None, None)
