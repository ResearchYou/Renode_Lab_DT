"""The host simulation runs the real nodes and judges them with the real validator."""
from __future__ import annotations

import importlib.util
import re
import shutil
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent
spec = importlib.util.spec_from_file_location("hostsim", HERE.parent / "hostsim.py")
hostsim = importlib.util.module_from_spec(spec)
sys.modules["hostsim"] = hostsim
spec.loader.exec_module(hostsim)

pytest.importorskip("labkit")
if shutil.which("cc") is None:
    pytest.skip("no C compiler", allow_module_level=True)


def test_reference_passes(tmp_path: Path) -> None:
    runs = hostsim.simulate(ROOT / "reference/firmware", [3], 2, tmp_path)
    assert [r["failed"] for r in runs] == [[]]


def test_ps20_three_rows_match_the_board(tmp_path: Path) -> None:
    """The three rows whose mutated limits sit at the board's timing phase: clim10's 12 ms
    crosslink silence, vlim20's >20 ms spool feedback and wd20's 22 ms INPUT gap."""
    import json
    import subprocess

    out = tmp_path / "mx"
    r = subprocess.run([sys.executable, str(HERE.parent / "matrix.py"), "--seeds", "3,14",
                        "--level", "2", "--jobs", "1", "--expected", "--out", str(out),
                        "clim10", "vlim20", "wd20"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    got = {f"{name}@{run['seed']}": set(run["failed"])
           for name, runs in json.loads((out / "matrix.json").read_text()).items() for run in runs}
    assert got == {
        "clim10@3": {"native-suite", "production", "comm-detect", "channel-loss", "crosslink-reject"},
        "clim10@14": {"native-suite", "production", "comm-detect", "valve-monitor", "channel-loss", "crosslink-reject"},
        "vlim20@3": {"native-suite", "production", "curtain-stop", "curtain-share", "mute-and-return", "two-hand", "estop-reset", "input-discrepancy", "channel-loss"},
        "vlim20@14": {"native-suite", "production", "curtain-stop", "curtain-share", "mute-and-return", "two-hand", "estop-reset", "input-discrepancy", "valve-monitor", "channel-loss"},
        "wd20@3": {"native-suite", "comm-classify", "channel-loss"},
        "wd20@14": {"native-suite", "comm-classify", "valve-monitor", "channel-loss"},
    }


def test_target_only_defect_is_seen_by_the_unit_board_and_the_run(tmp_path: Path) -> None:
    """__arm__ is defined for the channel and the unit board and not for the native suite."""
    fw = tmp_path / "fw"
    shutil.copytree(ROOT / "reference/firmware", fw)
    src = fw / "src/twohand.c"
    text = src.read_text()
    new = re.sub(r"(bool pg_twohand_update\([^{]*\{)",
                 r"\1\n#if defined(__arm__)\n    now_ms = 0u;\n#endif", text)
    assert new != text
    src.write_text(new)
    (run,) = hostsim.simulate(fw, [3], 2, tmp_path / "out")
    assert "two-hand" in run["failed"]
    assert "native-suite" in run["failed"] and "on the board" in run["details"]["native-suite"]


def test_the_plant_relays_between_the_channels_and_the_hmi(tmp_path: Path) -> None:
    """The HMI is linked to the plant only: a STATUS frame of each channel reaches it, and its command
    reaches both channels. The given channel drops HMI frames unread, so this build logs them first."""
    bld, dump, stage = tmp_path / "build", tmp_path / "dump", tmp_path / "stage"
    bld.mkdir()
    dump.mkdir()
    hostsim.build_trusted(bld)
    hostsim.suite.stage(ROOT / "reference/firmware", stage)
    src = stage / "src/main.c"
    text = src.read_text()
    old = "    if (f->type != PG_TYPE_INPUT || f->src != PG_ADDR_IO || f->dst != ch_addr) {"
    assert old in text
    src.write_text(text.replace(old, """    if (f->type == PG_TYPE_HMI) {
        log_post("GOT_HMI src=%u dst=%u", (unsigned)f->src, (unsigned)f->dst);
    }
""" + old, 1))
    hostsim.build_channel(stage, bld)
    elf = bld / "plant.so"
    plan = hostsim.sh([sys.executable, hostsim.TOOLS / "generate_plan.py", "--seed", 3, "--segment", "P"])
    (dump / "plan.jsonl").write_text(plan.stdout)
    gen = hostsim.sh([sys.executable, hostsim.TOOLS / "gen_resc_hmi.py", "--plant", elf, "--fake", elf, "--hmi", elf,
                      "--seed", 3, "--out-dir", dump])
    assert gen.returncode == 0, gen.stderr
    cfg = dump / "hostsim.cfg"
    cfg.write_text(hostsim.config_from_resc((dump / "hmi.resc").read_text(), bld, dump))
    assert hostsim.sh([bld / "hostsim", cfg], timeout=60).returncode == 0
    hmi = (dump / "n4.log").read_text()
    for ch in "AB":
        assert re.search(rf"^PG_HMI_STATUS t=\d+ src={ch} ", hmi, re.M), ch
    for node in ("n0", "n1"):
        assert "GOT_HMI src=64 dst=0" in (dump / f"{node}.log").read_text(), node


@pytest.mark.parametrize("halted, other", [("n1", "A"), ("n0", "B")])
def test_a_halted_channel_is_silent_behind_the_forwarder(tmp_path: Path, halted: str, other: str) -> None:
    """In segment N the crosslink runs through n3. A channel that halts in a closing stroke must still be
    missed: the other one's valve goes off within the statement's 45 ms, so n3 sends nothing for it."""
    bld, dump = tmp_path / "build", tmp_path / "dump"
    bld.mkdir()
    dump.mkdir()
    hostsim.build_trusted(bld)
    hostsim.suite.stage(ROOT / "reference/firmware", tmp_path / "stage")
    hostsim.build_channel(tmp_path / "stage", bld)
    elf = bld / "plant.so"
    gen = hostsim.sh([sys.executable, hostsim.TOOLS / "gen_resc_net.py", "--plant", elf, "--fake", elf, "--net", elf,
                      "--hmi", elf, "--seed", 3, "--out-dir", dump])
    assert gen.returncode == 0, gen.stderr
    halt_us = 1_200_000  # inside the first closing stroke, which begins at 0.84 s
    cfg = dump / "hostsim.cfg"
    cfg.write_text(hostsim.config_from_resc((dump / "net.resc").read_text(), bld, dump) + f"halt {halted} {halt_us}\n")
    assert hostsim.sh([bld / "hostsim", cfg], timeout=60).returncode == 0
    valve = [(int(t), ch, down) for t, ch, down in
             re.findall(r"^EVT (\d+) valve_cmd ch=([AB]) down=([01])", (dump / "n2.log").read_text(), re.M)]
    before = [down for t, ch, down in valve if ch == other and t <= halt_us]
    assert before[-1] == "1", "the ram was not closing at the halt"
    off = next(t for t, ch, down in valve if ch == other and down == "0" and t > halt_us)
    assert off - halt_us <= 45_000, off - halt_us


def test_a_channel_that_trusts_neither_of_two_telegrams_is_caught(tmp_path: Path) -> None:
    """Two telegrams at once are the one thing that marks a probe by its time. A channel that keeps what it
    knew before them takes no bad one of a pair; the lone bad telegram at the start of a "crc" probe, in the
    place of a good one, is what it takes and then keeps."""
    fw = tmp_path / "fw"
    shutil.copytree(ROOT / "reference/firmware", fw)
    src = fw / "src/crossmon.c"
    text = src.read_text()
    old = "    if (!pg_xstate_check(pdu, len, cm->rx_conn, &xs)) {"
    assert old in text
    src.write_text(text.replace(old, """#if defined(__arm__)
    static struct pg_crossmon before;
    static uint32_t last_rx_ms;

    if (cm->seen_valid && (uint32_t)(now_ms - last_rx_ms) < 2u) {
        *cm = before;
        cm->last_valid_ms = now_ms;
        return false;
    }
    last_rx_ms = now_ms;
    before = *cm;
    (void)pg_xstate_check(pdu, len, cm->rx_conn, &xs);
    cm->synced = false;
    if (false) {
#else
    if (!pg_xstate_check(pdu, len, cm->rx_conn, &xs)) {
#endif""", 1))
    (run,) = hostsim.simulate(fw, [3], 2, tmp_path / "out")
    assert "crosslink-reject" in run["failed"]
    assert "crc" in run["details"]["crosslink-reject"]
