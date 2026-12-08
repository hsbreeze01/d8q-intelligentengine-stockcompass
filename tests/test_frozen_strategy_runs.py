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
    one = publish(tmp_path, "chanlun", base)
    second = publish(
        tmp_path, "stock2", dict(base, snapshot_id="replacement", results={})
    )
    selection = select(tmp_path, one)
    assert select(tmp_path, one) == selection
    with pytest.raises(ValueError, match="do not match"):
        select(tmp_path, one, second)
    assert (tmp_path / "selection" / (selection + ".json")).exists()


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
