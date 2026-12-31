"""D1: the interface trimmed. Every function ss.h declares as the student's is defined in the
stubs and called by main.c, by the smoke's target file or by the host suite; the three removed
names are gone."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

PURE = {"ss_um_to_steps", "ss_steps_to_um", "ss_ramp_steps", "ss_move_shape", "ss_interval_us"}
TARGET = {"ss_start", "ss_move", "ss_home"}
GONE = {"ss_deadline_us", "ss_stop", "ss_answer"}


def student_names():
    text = (ROOT / "firmware/include/ss.h").read_text()
    block = text[text.index("/* yours, pure"):text.index("/* the harness")]
    return set(re.findall(r"\b(ss_[a-z_]+)\s*\(", block))


def definitions(path):
    src = Path(path).read_text()
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    names = set()
    for m in re.finditer(r"(?:^|\n)(?:static\s+)?(?:bool|void|int32_t|uint32_t|int)\s+(ss_[a-z_]+)\s*\([^;]*?\)\s*\{",
                         src):
        names.add(m.group(1))
    return names


def test_interface_names_and_stubs():
    names = student_names()
    assert names == PURE | TARGET
    pure_defs = definitions(ROOT / "firmware/src/ss_pure.c")
    target_defs = definitions(ROOT / "firmware/src/slidestage.c")
    assert pure_defs == PURE
    assert target_defs == TARGET
    assert not (PURE | TARGET) & GONE


def test_every_student_function_is_called():
    main = (ROOT / "firmware/src/main.c").read_text()
    smoke_target = (ROOT / "trusted/smoke/smoke/slidestage.c").read_text()
    smoke_pure = (ROOT / "trusted/smoke/smoke/ss_pure.c").read_text()
    driver = (ROOT / "trusted/native/driver.c").read_text()
    for name in PURE:
        assert re.search(rf"\blk_ret_[iu]64\({name}\(|^\t{name}\(", driver, re.M), name
        assert re.search(rf"\b{name}\s*\(", smoke_target + smoke_pure), name
    for name in TARGET:
        assert re.search(rf"\b{name}\s*\(", main), name


def test_the_three_names_are_gone():
    for rel in ("firmware/include/ss.h", "firmware/src/ss_pure.c", "firmware/src/slidestage.c"):
        text = (ROOT / rel).read_text()
        assert "ss_deadline_us" not in text, rel
        assert "ss_answer" not in text, rel
    h = (ROOT / "firmware/include/ss.h").read_text()
    assert "ss_stop" not in h and "ss_answer" not in h and "ss_deadline_us" not in h
    # target-side stub has neither ss_stop nor ss_answer
    assert not re.search(r"\bss_stop\s*\(", (ROOT / "firmware/src/slidestage.c").read_text())
    assert not re.search(r"\bss_answer\s*\(", (ROOT / "firmware/src/slidestage.c").read_text())
    # smoke: ss_stop is static, ss_answer is gone, ss_deadline_us is gone
    smoke = (ROOT / "trusted/smoke/smoke/slidestage.c").read_text()
    assert "static void ss_stop(void)" in smoke
    assert "ss_answer(" not in smoke
    pure = (ROOT / "trusted/smoke/smoke/ss_pure.c").read_text()
    assert "ss_deadline_us" not in pure
