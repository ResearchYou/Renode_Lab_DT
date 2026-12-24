"""retry255 in the lab client: retries ssh refusals (exit 255) and nothing else."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

LAB = Path(__file__).resolve().parents[1] / "lab"


def retry_function() -> str:
    match = re.search(r"^retry255\(\) \{.*?^\}$", LAB.read_text(), re.S | re.M)
    assert match, "retry255 not found in factory/bin/lab"
    # No real sleeping in tests.
    return match.group(0).replace("sleep $(( attempt + RANDOM % 4 ))", "true")


def run(fake: str, tmp_path: Path) -> subprocess.CompletedProcess:
    script = f"set -euo pipefail\n{retry_function()}\n{fake}\nretry255 fake\n"
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True, cwd=tmp_path, timeout=30)


def test_retries_until_the_command_connects(tmp_path: Path) -> None:
    fake = 'fake() { n=$(cat count 2>/dev/null || echo 0); echo $((n+1)) > count; [ "$n" -ge 2 ] || return 255; echo connected; }'
    result = run(fake, tmp_path)
    assert result.returncode == 0
    assert result.stdout.strip() == "connected"
    assert (tmp_path / "count").read_text().strip() == "3"
    assert result.stderr.count("ssh refused") == 2


def test_other_exit_codes_are_returned_at_once(tmp_path: Path) -> None:
    fake = 'fake() { echo x >> calls; return 1; }'
    result = run(fake, tmp_path)
    assert result.returncode == 1
    assert (tmp_path / "calls").read_text().count("x") == 1


def test_gives_up_after_six_refusals(tmp_path: Path) -> None:
    fake = 'fake() { echo x >> calls; return 255; }'
    result = run(fake, tmp_path)
    assert result.returncode == 255
    assert (tmp_path / "calls").read_text().count("x") == 6


def test_a_refused_call_is_retried_without_the_shared_connection(tmp_path: Path) -> None:
    """The shared connection takes 10 sessions; the retry must not go back to it."""
    text = LAB.read_text()
    direct = re.search(r"^direct\(\) \{.*?^\}$", text, re.S | re.M)
    assert direct, "direct not found in factory/bin/lab"
    fake = ('fake() { echo "$*" >> calls; case "$*" in *ControlMaster=auto*) return 255;; esac; echo connected; }')
    script = (f"set -euo pipefail\nHOME=/home/x\n{direct.group(0)}\n{retry_function()}\n{fake}\n"
              "retry255 fake -o ControlMaster=auto -o ControlPath=/home/x/.ssh/lab-cm-%C host "
              "'ssh -o ControlMaster=auto -o ControlPath=/home/x/.ssh/lab-cm-%C'\n")
    result = subprocess.run(["bash", "-c", script], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    calls = (tmp_path / "calls").read_text().splitlines()
    assert len(calls) == 2
    assert "ControlMaster=auto" in calls[0]
    assert calls[1] == ("-o ControlMaster=no -o ControlPath=none host "
                        "ssh -o ControlMaster=no -o ControlPath=none")


def test_a_run_gets_a_connection_of_its_own_and_an_honest_copy_back() -> None:
    text = LAB.read_text()
    assert 'LAB_RSSH=rssh_own remote run' in text
    assert "the limit is 42" in text
    copy_back = text[text.index("if retry255 rsync -a -e"):]
    assert copy_back.index("run directory copied to") < copy_back.index("could not copy the run directory back")
    assert '[ "$rc" -ne 0 ] || rc=255' in copy_back
