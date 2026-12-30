"""A persona session never straddles the engine's restart at 04:00."""
import os
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "rounds" / "chain-round.sh"


@pytest.mark.parametrize(
    "start, minutes, answer",
    [
        ("2026-12-30 23:00", 120, "yes"),
        ("2026-12-31 01:50", 120, "yes"),
        ("2026-12-31 01:51", 120, "no"),
        ("2026-12-31 00:01", 230, "no"),
        ("2026-12-31 05:01", 150, "yes"),
    ],
)
def test_session_ends_before_the_restart(start, minutes, answer, tmp_path):
    (tmp_path / "lab-sessions" / "logs").mkdir(parents=True)
    env = dict(os.environ, HOME=str(tmp_path), NOW=str(int(datetime.fromisoformat(start).timestamp())))
    out = subprocess.run(
        ["bash", str(SCRIPT), "--may-start", str(minutes)], env=env, capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == answer
