"""The validator accepts what the firmware's own code computes, in both trees.

The log text and the meteo values are checked against models written in halo_check.py and
halo_ref.py. These tests compile the starter's and the reference's logbook.c and atmosphere.c
natively and feed their real output to the validator's rules, so a rule that the shipped code
cannot meet fails here and not in a participant's run.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parents[1]
sys.path.insert(0, str(REPO / "trusted/tools"))
sys.path.insert(0, str(REPO / "trusted/common"))
import halo_check  # noqa: E402
import halo_ref  # noqa: E402

CC = shutil.which("cc")
pytestmark = pytest.mark.skipif(CC is None, reason="no native C compiler")


@pytest.fixture(scope="module", params=["firmware", "reference/firmware"])
def program(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Path:
    tree = REPO / request.param
    out = tmp_path_factory.mktemp("fw") / "fw_text"
    subprocess.run([CC, "-std=gnu11", "-w", f"-I{TESTS / 'zstub'}", f"-I{tree / 'include'}",
                    f"-I{tree / 'src'}", "-DCONFIG_HALO_LEVEL=2", "-o", str(out),
                    str(TESTS / "fw_text.c"), str(tree / "src/atmosphere.c"),
                    str(tree / "src/frame.c"), "-lm"], check=True)
    return out


def level2_commands() -> list[tuple[int, int, int]]:
    """(send time, id, op) as trusted/bc/src/plan.c has them, up to the second DUMP_LOG."""
    cmds = [(3_000_000, 170, 2), (3_500_000, 171, 2), (4_000_000, 172, 2)]
    cmds += [(6_500_000 + i // 16 * 9000 + i % 16 * 41, i + 1, 0) for i in range(160)]
    cmds += [(7_000_000, 174, 3)]
    cmds += [(7_499_500 + i * 1400, 161 + i, 4) for i in range(6)]
    cmds += [(7_800_000, 167, 1), (7_850_000, 168, 1), (7_900_000, 169, 5), (8_500_000, 173, 2)]
    return cmds


def dump(program: Path, cmds: list[tuple[int, int, int]]) -> bytes:
    events = [(t, f"c {cid} {op}") for t, cid, op in cmds]
    events += [(t * 1000, f"m {t // 100}") for t in range(0, 8600, 100)]
    script = "\n".join(line for _, line in sorted(events, key=lambda e: e[0]))
    out = subprocess.run([str(program), "log"], input=script, capture_output=True, text=True,
                         check=True)
    return bytes.fromhex(out.stdout)


def log_of(cmds: list[tuple[int, int, int]]) -> halo_check.LogData:
    log = halo_check.LogData()
    for t, cid, op in cmds:
        log.cmd.append({"t_us": t, "id": cid, "op": op})
        log.ack.append({"t_us": t + 900, "id": cid})
    return log


def test_the_firmwares_own_dump_holds_every_command(program: Path) -> None:
    cmds = level2_commands()
    text = dump(program, cmds)
    assert len(text) == 512
    assert halo_check._commands_not_in_dump(log_of(cmds), 8_600_000, text) == []


@pytest.mark.parametrize("missing", [170, 80, 160, 168, 173])
def test_one_command_missing_from_the_dump_is_seen(program: Path, missing: int) -> None:
    """One character per record cannot name every command: the loss of id 1 or id 169 alone is
    hidden by a meteo record with the same character. The rule is for stubs and lost bursts."""
    cmds = level2_commands()
    text = dump(program, [c for c in cmds if c[1] != missing])
    assert halo_check._commands_not_in_dump(log_of(cmds), 8_600_000, text) != []


def test_the_firmwares_own_model_is_well_inside_the_tolerance(program: Path) -> None:
    out = subprocess.run([str(program), "meteo"], capture_output=True, text=True, check=True)
    worst_p = worst_t = 0.0
    for line in out.stdout.splitlines():
        t_ms, pressure, temp = (int(v) for v in line.split())
        worst_p = max(worst_p, abs(pressure - halo_ref.pressure_pa(t_ms / 1000)))
        worst_t = max(worst_t, abs(temp - (halo_ref.temp_k(t_ms / 1000) - halo_ref.K0) * 100))
    assert worst_p < 0.75 * halo_check.PRESSURE_TOL_PA, worst_p
    assert worst_t < 0.75 * halo_check.TEMP_TOL_CDEG, worst_t
