"""Read immutable, explicitly selected strategy research artifacts."""

import hashlib
import json
import os
import re
from pathlib import Path

from flask import Blueprint, abort, jsonify

bp = Blueprint("research_runs", __name__)


@bp.get("/research/runs/<strategy>/<run_id>/<code>")
def detail(strategy, run_id, code):
    directory = os.environ.get("COMPASS_RESEARCH_RUNS_DIR")
    if (
        not directory
        or strategy not in ("stock2", "chanlun")
        or not re.fullmatch(r"[a-f0-9]{64}", run_id)
    ):
        abort(404)
    path = Path(directory) / strategy / (run_id + ".json")
    if not path.is_file():
        abort(404)
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != run_id:
        abort(409)
    run = json.loads(payload)
    if code not in run["results"]:
        abort(404)
    return jsonify(
        run_id=run_id,
        strategy=strategy,
        as_of=run["as_of"],
        snapshot_id=run["snapshot_id"],
        usage=run["usage"],
        result=run["results"][code],
        events=run["events"].get(code, []),
    )
