"""The interface of hc.h: every function it marks as the participant's is defined in the stubs,
documented, and called by the harness or a suite; the pure files are plain C."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
H = ROOT / "firmware/include/hc.h"

PURE = {"hc_counts_to_mv", "hc_power_mw", "hc_mean_power_mw", "hc_step", "hc_charge_stage"}
TARGET = {"hc_start", "hc_tick"}
PURE_FILES = [ROOT / "firmware/src/hc_pure.c", ROOT / "firmware/src/hc_pure.h", H,
              *sorted((ROOT / "tests/data/pure").glob("*.c"))]


def code(path):
    return re.sub(r"/\*.*?\*/|//[^\n]*", "", Path(path).read_text(), flags=re.S)


def declared(start, end):
    text = H.read_text()
    block = text[text.index(start):text.index(end)]
    return set(re.findall(r"\b(hc_[a-z0-9_]+)\s*\(", re.sub(r"/\*.*?\*/", "", block, flags=re.S)))


def definitions(path):
    return set(re.findall(r"^(?:int|void)\s+(hc_[a-z0-9_]+)\s*\([^;{]*\)\s*\{", code(path), re.M))


def test_the_participants_functions():
    assert declared("/* yours, pure", "/* the board */") == PURE
    assert declared("/* yours, target side */", "void hc_bench_init") == TARGET
    assert definitions(ROOT / "firmware/src/hc_pure.c") == PURE
    assert definitions(ROOT / "firmware/src/heliocharge.c") == TARGET


def test_every_pure_one_has_its_sentence():
    text = H.read_text()
    for name in PURE:
        assert re.search(rf"\*/\n(?:int|void) {name}\(", text), name


def test_every_one_is_called():
    for path, names in ((ROOT / "trusted/native/driver.c", PURE),
                        (ROOT / "firmware/tests/test_pure.c", PURE),
                        (ROOT / "firmware/src/main.c", TARGET)):
        for name in names:
            assert re.search(rf"\b{name}\s*\(", code(path)), (path.name, name)


def test_no_zephyr_header_in_the_pure_files():
    for path in PURE_FILES:
        for header in re.findall(r"#include\s+[<\"]([^>\"]+)[>\"]", code(path)):
            assert header in ("hc.h", "hc_pure.h", "stdint.h", "stddef.h", "stdbool.h",
                              "stdlib.h", "string.h"), (path.name, header)
