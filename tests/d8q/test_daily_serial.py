from pathlib import Path
import subprocess

import pytest


DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
SERIAL = DEPLOY / "serial"


@pytest.mark.parametrize("job", ["stock2", "breakout"])
def test_full_batch_inside_lock(job, tmp_path):
    unit = f"d8q-{job}-daily.service"
    base = (DEPLOY / unit).read_text().splitlines()
    command = next(
        line.split("=", 1)[1] for line in base if line.startswith("ExecStart=")
    )
    conf = (SERIAL / (unit + ".d") / "70-serial.conf").read_text()
    assert "ExecStart=\nExecStartPost=\n" in conf
    assert conf.endswith(
        f"ExecStart=/usr/bin/flock --verbose --close -w 1200 -E 75 /run/d8q-strategy-daily.lock /bin/sh /etc/d8q/serial/daily.sh {job} {command}\n"
    )
    # No external command below can touch production or send files.
    script = (SERIAL / "daily.sh").read_text()
    for name in ("rsync", "setfacl"):
        stub = tmp_path / name
        stub.write_text('#!/bin/sh\necho "' + name + ' $*"\nexit "${FAIL:-0}"\n')
        stub.chmod(0o700)
        script = script.replace("/usr/bin/" + name, str(stub))
    script = script.replace("/var/lib/d8q", str(tmp_path)).replace(
        "/bin/date +%F", "echo 2026-12-28"
    )
    path = tmp_path / "run.sh"
    path.write_text(script)
    forward = tmp_path / "stock2/daily/forward/2026-12-28.json.gz"
    forward.parent.mkdir(parents=True)
    forward.touch()

    def run(command, fail="0"):
        return subprocess.run(
            ["/bin/sh", path, job, command],
            env={"BREAKOUT_INBOX": "test-inbox", "FAIL": fail},
            capture_output=True,
            text=True,
        )

    assert "deliver" not in run("/usr/bin/false").stdout
    assert run("/usr/bin/false").returncode == 1
    failed = run("/usr/bin/true", "13")
    assert failed.returncode == 13 and "phase=done" not in failed.stdout
    ok = run("/usr/bin/true")
    assert ok.returncode == 0 and "phase=done" in ok.stdout
    if job == "stock2":
        assert ok.stdout.count("rsync ") == 2 and "stock2-001/forward/" in ok.stdout
        forward.unlink()
        assert run("/usr/bin/true").returncode != 0
    else:
        assert "setfacl " in ok.stdout and "test-inbox" in ok.stdout
