"""Combine a frozen market export with a verified dated event and benchmark capture."""

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile


def combine(archive, context, coverage_id, output):
    def read(kind, digest):
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("Invalid context ID")
        payload = (context / kind / (digest + ".json")).read_bytes()
        if hashlib.sha256(payload).hexdigest() != digest:
            raise ValueError("Context digest mismatch")
        return json.loads(payload)

    report = read("coverage", coverage_id)
    if report["errors"] or "index" not in report["completed"]:
        raise ValueError("Research context capture is incomplete")
    complete = False
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        path = Path(tmp.name)
    try:
        with gzip.open(archive, "rt") as src, gzip.open(path, "wt") as dest:

            def emit(item):
                dest.write(json.dumps(item, ensure_ascii=False) + "\n")

            for line in src:
                item = json.loads(line)
                if complete:
                    raise ValueError("Input continued after completion")
                if item["kind"] == "manifest":
                    item["context_id"] = coverage_id
                    item["context_start"] = report["start"]
                    item["context_end"] = report["end"]
                    symbols = set(item["codes"] or [])
                    emit(item)
                elif item["kind"] == "complete":
                    complete = True
                elif (
                    item["kind"] not in ("events", "index")
                    or not report["start"] <= item["row"]["date"] <= report["end"]
                ):
                    dest.write(line)
            if not complete:
                raise ValueError("Truncated input")
            for day, identity in sorted(report["completed"].items()):
                if day == "index":
                    for row in read("index", identity)["bars"]:
                        emit(dict(kind="index", row=dict(row, stock_code="000300")))
                else:
                    batch = read("events", identity)
                    for row in batch["rows"]:
                        if not symbols or row["stock_code"] in symbols:
                            emit(
                                dict(
                                    kind="events",
                                    row=dict(row, observed_at=batch["observed_at"]),
                                )
                            )
            emit(dict(kind="complete"))
        os.link(path, output)
    finally:
        path.unlink()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("context", type=Path)
    p.add_argument("coverage_id")
    p.add_argument("output", type=Path)
    a = p.parse_args()
    combine(a.archive, a.context, a.coverage_id, a.output)
