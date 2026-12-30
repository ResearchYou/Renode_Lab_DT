"""The MeterLink references and starters (R1..R3): tree shape, clean reference sources,
level 2 starter = level 1 reference plus TODO(level 2), typed-line counts."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import typed_lines  # noqa: E402

SOURCES = ("ml_frame.c", "meterlink.c")
REF1 = ROOT / "reference" / "firmware-l1" / "src"
REF2 = ROOT / "reference" / "firmware-l2" / "src"
START1 = ROOT / "firmware" / "src"
START2 = ROOT / "levels" / "2" / "firmware" / "src"
SMOKE_SWITCHES = ("stop_and_wait", "rnr_as_rr", "resend_oldest", "t1_50ms", "idle_from_connect")


def body(src, signature):
    m = re.search(re.escape(signature) + r"\s*\{.*?\n\}", src, re.S)
    assert m, signature
    return [line.strip() for line in m.group(0).splitlines()
            if line.strip() and not line.strip().startswith("/*")]


def test_reference_tree_shape():
    for src in (REF1, REF2, START2):
        for name in SOURCES:
            assert (src / name).is_file(), src / name
    assert (ROOT / "levels" / "1" / "LEVEL").read_text(encoding="ascii").strip() == "1"
    assert (ROOT / "levels" / "2" / "LEVEL").read_text(encoding="ascii").strip() == "2"
    assert (START1 / "ml_frame.c").is_file() and (START1 / "meterlink.c").is_file()
    stage = (ROOT / "trusted" / "tools" / "stage.sh").read_text(encoding="ascii")
    assert '"$ROOT/reference" "$ROOT/levels"' in stage


def test_reference_has_no_ifdef_and_no_smoke_switch():
    for directory in (REF1, REF2):
        for path in directory.iterdir():
            text = path.read_text(encoding="ascii")
            assert "#if" not in text, path
            assert "#ifdef" not in text, path
            for name in SMOKE_SWITCHES:
                assert name not in text, (path, name)


def test_level1_reference_keeps_the_stub_bodies():
    stub = (START1 / "ml_frame.c").read_text(encoding="ascii")
    ref = (REF1 / "ml_frame.c").read_text(encoding="ascii")
    assert body(ref, "bool ml_may_send(uint8_t vs, uint8_t va, uint8_t window)") == \
        body(stub, "bool ml_may_send(uint8_t vs, uint8_t va, uint8_t window)")
    assert body(ref, "uint8_t ml_acked(uint8_t nr, uint8_t va, uint8_t vs)") == \
        body(stub, "uint8_t ml_acked(uint8_t nr, uint8_t va, uint8_t vs)")


def test_level2_starter_is_level1_reference_apart_from_todo_lines():
    for name in SOURCES:
        ref = (REF1 / name).read_text(encoding="ascii").splitlines()
        starter = (START2 / name).read_text(encoding="ascii").splitlines()
        assert any("TODO(level 2)" in line for line in starter), name
        stripped = [line for line in starter if "TODO(level 2)" not in line]
        assert stripped == ref, name
    ml_frame = (START2 / "ml_frame.c").read_text(encoding="ascii")
    assert body(ml_frame, "bool ml_may_send(uint8_t vs, uint8_t va, uint8_t window)") == \
        body((START1 / "ml_frame.c").read_text(encoding="ascii"),
             "bool ml_may_send(uint8_t vs, uint8_t va, uint8_t window)")
    assert body(ml_frame, "uint8_t ml_acked(uint8_t nr, uint8_t va, uint8_t vs)") == \
        body((START1 / "ml_frame.c").read_text(encoding="ascii"),
             "uint8_t ml_acked(uint8_t nr, uint8_t va, uint8_t vs)")


def test_typed_lines_printed_and_under_cap(capsys):
    for level, starter, reference in ((1, START1, REF1), (2, START2, REF2)):
        per, total = typed_lines.counts(starter, reference)
        print(f"level {level}: {per} total {total}")
        assert all(per[name] > 0 for name in SOURCES)
        assert total <= 250, (level, total)
    captured = capsys.readouterr().out
    assert "level 1:" in captured and "level 2:" in captured