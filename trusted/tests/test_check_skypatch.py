"""The verdicts on a recorded winter of the reference (seed 2, image sp13-t2) and on changed copies of it."""
import re
import tarfile
from pathlib import Path
from typing import Callable

import check_skypatch as ck
import pytest

FIXTURE = Path(__file__).with_name("fixtures") / "reference_seed2.tar.gz"
A, B, C, V2 = 3, 1, 2, 58  # parts and radio id of v2 in this winter


@pytest.fixture()
def run_dir(tmp_path: Path) -> Path:
    with tarfile.open(FIXTURE) as tar:
        tar.extractall(tmp_path, filter="data")
    return tmp_path


def failed(run: Path) -> set[str]:
    return {v.id for v in ck.judge(ck.load(run)) if not v.ok}


def test_the_reference_passes(run_dir: Path) -> None:
    assert failed(run_dir) == set()


def replace(log: str, pattern: str, new: str, count: int = 0) -> Callable[[Path], None]:
    def change(run: Path) -> None:
        text, n = re.subn(pattern, new, (run / log).read_text(), count=count, flags=re.M)
        assert n, pattern
        (run / log).write_text(text)
    return change


def add(log: str, line: str) -> Callable[[Path], None]:
    """Put the line where its time stamp belongs."""
    def change(run: Path) -> None:
        lines = (run / log).read_text().splitlines()
        stamp = re.compile(r"^\w+ t=(\d+) ")
        t = int(stamp.match(line)[1])
        at = next((i for i, x in enumerate(lines) if (found := stamp.match(x)) and int(found[1]) > t), len(lines))
        (run / log).write_text("\n".join([*lines[:at], line, *lines[at:]]) + "\n")
    return change


def both(*changes: Callable[[Path], None]) -> Callable[[Path], None]:
    def change(run: Path) -> None:
        for one in changes:
            one(run)
    return change


def code_3(st: int, t: int) -> Callable[[Path], None]:
    return add("n3.log", f"GW t={t} rx RESULT st={st} id={V2} code=3")


CASES = {
    # Rule 1: an offer for the slot a station runs from gets code 3, on trial or after a rollback.
    "code 3 after the rollback": (code_3(B, 97600000), ""),
    "code 3 on trial": (both(code_3(C, 46000000), add("driver.log", f"DRV t=46003000 JOURNAL st={C} at=RESULT id={V2} code=3 "
                                                      f"active=0 pending=1 trial=1 attempts=1 counter=1 jid={V2} jprogress=32768")), ""),
    "code 3 for v2 on the old image": (code_3(A, 20000000), "all-updated"),
    "code 3 for v2 on trial of the crashing one": (code_3(B, 92000000), "all-updated"),
    "never confirmed": (replace("n3.log", rf"^GW t=\d+ rx CONFIRMED st={C} .*\n", ""), "all-updated"),
    "journal says no counter at CONFIRMED": (replace("driver.log", rf"(JOURNAL st={C} at=CONFIRMED .* counter=)2", r"\g<1>1"), "all-updated"),
    "8,193 bytes behind": (replace("driver.log", rf"(GET st={A} id={V2} off=12528 .*jprogress=)\d+", r"\g<1>4335", 1), "resume-after-cut"),
    "8,192 bytes behind": (replace("driver.log", rf"(GET st={A} id={V2} off=12528 .*jprogress=)\d+", r"\g<1>4336", 1), ""),
    "result before record": (replace("driver.log", rf"(JOURNAL st={C} at=RESULT id={V2} code=0 .*?)trial=1", r"\1trial=0"), "commit-cut"),
    "old image after the commit cut": (replace("driver.log", r"(t=45338526 BOOT st=2 slot=)1 image=v2-b", r"\g<1>0 image=v1-a"), "commit-cut"),
    "attempt not counted": (replace("driver.log", r"(t=62686040 .*attempts=)2", r"\g<1>1"), "trial-cut"),
    "a fourth attempt": (replace("driver.log", r"^DRV t=97133107 BOOT.*$", "DRV t=95000000 BOOT st=1 slot=0 image=v2-bad active=1 pending=0 trial=1 attempts=4 counter=2 jid=51 jprogress=33792\n\\g<0>"), "rollback"),
    "forged image answered with 5": (replace("n3.log", rf"(rx RESULT st={B} id={V2} code=)1", r"\g<1>5"), "forged-rejected"),
    "no verification": (replace("driver.log", r"^DRV t=\d+ VERIFY.*\n", ""), "forged-rejected"),
    "verification of the running slot": (replace("driver.log", r"(VERIFY st=\d slot=)1", r"\g<1>0"), "forged-rejected"),
    "refusal at an offer that left after another commit": (replace("driver.log", r"(JOURNAL st=1 at=RESULT id=108 code=2 .*?)trial=0", r"\1trial=1"), ""),
    "trial of the refused image": (replace("driver.log", rf"(JOURNAL st={B} at=RESULT id={V2} code=1 .*?)trial=0", r"\1trial=1"), "forged-rejected"),
    "v0 answered with 0": (replace("n3.log", r"(rx RESULT st=3 id=227 code=)2", r"\g<1>0"), "downgrade-rejected"),
    "counter 1 at the end": (replace("n3.log", r"^GW t=\d+ rx RESULT st=2 id=108 .*\n", ""), "downgrade-rejected"),
    "cut image answered with 0": (replace("n3.log", rf"(rx RESULT st={C} id=103 code=)4", r"\g<1>0"), "truncated-rejected"),
    "no answer for the wrong slot": (replace("n3.log", rf"^GW t=\d+ rx RESULT st={C} id=57 .*\n", ""), "erase-discipline"),
    "running slot erased": (replace("driver.log", r"(t=25601981 ERASE st=1 sector=)6", r"\g<1>5"), "erase-discipline"),
    "slot not blank": (replace("driver.log", r"^DRV t=65018008 ERASE.*\n(.*)blank=1", r"\1blank=0"), "erase-discipline"),
    "every DATA twice": (replace("n3.log", rf"^GW t=\d+ tx DATA st={C} .*$", r"\g<0>\n\g<0>"), "airtime"),
}


@pytest.mark.parametrize("name", CASES)
def test_one_change_fails_its_check(run_dir: Path, name: str) -> None:
    change, check = CASES[name]
    change(run_dir)
    assert failed(run_dir) == ({check} if check else set())


def test_26_seconds_without_a_frame_fail_no_silence(run_dir: Path) -> None:
    lines = (run_dir / "n3.log").read_text().splitlines()
    kept = [x for x in lines if not (" rx HELLO st=2 " in x and 0 < int(x.split()[1][2:]) - 46000000 < 18000000)]
    text = "\n".join(kept)
    assert ck.SILENCE_S == 25.0
    (run_dir / "n3.log").write_text(text + "\n")
    longest = max(ck.silences(ck.load(run_dir), 2))
    assert ("no-silence" in failed(run_dir)) == (longest > 25.0)


def test_a_log_without_the_end_of_the_witness_is_not_judged(run_dir: Path) -> None:
    replace("driver.log", r"^DRV t=\d+ END.*\n", "")(run_dir)
    with pytest.raises(ValueError):
        ck.load(run_dir)
