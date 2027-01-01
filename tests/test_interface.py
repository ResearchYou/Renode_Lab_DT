"""The interface of rl.h: every function it marks as the participant's is defined in the stubs and
called by main.c, by the smoke or by the host suite; no two macros say the same thing."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
H = ROOT / "firmware/include/rl.h"

PURE = {"rl_conflict", "rl_points_need", "rl_admits", "rl_aspect"}
TARGET = {"rl_start", "rl_scan"}

# what each macro stands for; a new macro needs a line here
MEANING = {
    "RL_ROUTES": "number of routes",
    "RL_POINTS": "number of points",
    "RL_SECTIONS": "number of track sections",
    "RL_SIGNALS": "number of signals",
    "RL_ANSWER_US": "limit from a request to its answer",
    "RL_GREEN_OFF_US": "limit from a deciding change to red",
    "RL_DRIVE_OFF_US": "limit from detection to the drive off",
    "RL_TIMEOUT_US": "time without detection after which a route fails",
    "RL_CANCEL_LOCK_US": "lock after a cancel under a train",
    "RL_FREE_US": "time a circuit reads free before it counts",
}


def code(path):
    return re.sub(r"/\*.*?\*/|//[^\n]*", "", Path(path).read_text(), flags=re.S)


def student_names():
    text = H.read_text()
    block = text[text.index("/* yours, pure"):text.index("void rl_bench_init")]
    return set(re.findall(r"\b(rl_[a-z_]+)\s*\(", re.sub(r"/\*.*?\*/", "", block, flags=re.S)))


def definitions(path):
    return set(re.findall(r"^(?:int|void)\s+(rl_[a-z_]+)\s*\([^;{]*\)\s*\{", code(path), re.M))


def calls(path, name):
    """True when `name` is called in the file: not only declared or defined there."""
    src = code(path)
    src = re.sub(rf"^(?:int|void)\s+{name}\s*\([^;{{]*\)\s*(?=\{{)", "", src, flags=re.M)
    return re.search(rf"\b{name}\s*\(", src) is not None


def test_the_student_functions_are_the_six():
    assert student_names() == PURE | TARGET


def test_every_one_is_defined_in_the_stubs():
    assert definitions(ROOT / "firmware/src/rl_pure.c") == PURE
    assert definitions(ROOT / "firmware/src/raillock.c") == TARGET


def test_every_one_is_called():
    callers = [ROOT / "firmware/src/main.c", *sorted((ROOT / "trusted/smoke/smoke").glob("*.c")),
               ROOT / "trusted/native/driver.c"]
    for name in PURE | TARGET:
        assert any(calls(p, name) for p in callers), name
    for name in PURE:
        assert calls(ROOT / "trusted/native/driver.c", name), name
    for name in TARGET:
        assert calls(ROOT / "firmware/src/main.c", name), name


def test_no_two_macros_have_the_same_value_and_meaning():
    macros = dict(re.findall(r"^#define\s+(RL_\w+)\s+(\S+)\s*$", H.read_text(), re.M))
    assert set(macros) == set(MEANING)
    said = [(int(v, 0), MEANING[k]) for k, v in macros.items()]
    assert len(said) == len(set(said)), said


def test_the_suite_names_what_rl_h_declares():
    sys.path.insert(0, str(ROOT / "trusted" / "native"))
    driver = code(ROOT / "trusted/native/driver.c")
    assert set(re.findall(r'\{"(\w+)",', driver)) == {n[3:] for n in PURE}
