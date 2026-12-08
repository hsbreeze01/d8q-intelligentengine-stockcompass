import gzip
import json
from pathlib import Path

import pytest
from compass.multistrategy.replay import publish, run, select


def test_revisions_are_immutable_and_cannot_mix(tmp_path):
    base = {
        "snapshot_id": "first",
        "as_of": "2026-11-30",
        "observed_at": "2026-12-01T00:00:00Z",
        "universe": ["600000"],
        "confirmed_signals": [],
    }
    first = publish(
        tmp_path,
        "stock2",
        dict(
            base,
            strategy="stock2",
            usage="historical_research",
            results={
                "600000": {"status": "computed", "buy": 1, "sell": 0},
                "600001": {"status": "computed", "buy": 1, "sell": 1},
            },
        ),
    )
    selection = select(tmp_path, "stock2", first)
    empty = publish(
        tmp_path,
        "chanlun",
        dict(base, strategy="chanlun", usage="historical_research", results={}),
    )
    select(tmp_path, "chanlun", empty)
    assert select(tmp_path, "stock2", first) == selection
    result = json.loads(
        (tmp_path / "stock2" / "selections" / (selection + ".json")).read_text()
    )
    assert [row["code"] for row in result["candidates"]] == ["600000"]


def test_incomplete_capture_does_not_publish(tmp_path):
    path = tmp_path / "invalid.gz"
    with gzip.open(path, "wt") as f:
        f.write(
            json.dumps({"kind": "manifest", "start": "2026-11-30", "end": "2026-11-30"})
            + "\n"
        )
    with pytest.raises(ValueError, match="Incomplete snapshot"):
        run(path, tmp_path, "2026-11-30", "stock2")
    assert not (tmp_path / "stock2").exists()


def test_chanlun_signal_revisions_do_not_change_stock2_run_or_selection(tmp_path):
    path = tmp_path / "archive.gz"

    def stock2_ids(signal):
        with gzip.open(path, "wt") as f:
            for record in (
                dict(
                    kind="manifest",
                    start="2026-09-01",
                    end="2026-11-30",
                    observed_at="2026-12-01T00:00:00Z",
                    codes=[],
                ),
                dict(kind="chanlun", row=signal),
                dict(kind="complete"),
            ):
                f.write(json.dumps(record) + "\n")
        rid = run(path, tmp_path, "2026-11-30", "stock2")
        return rid, select(tmp_path, "stock2", rid)

    assert stock2_ids({"id": 1}) == stock2_ids({"id": 2})
