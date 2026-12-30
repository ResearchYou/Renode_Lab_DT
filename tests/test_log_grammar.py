"""The log grammar of panel.log: every committed excerpt line is one trusted record, and an
unexpected line type is rejected."""
import gzip
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import measure  # noqa: E402

DATA = Path(__file__).parent / "data"


def test_committed_excerpts_match_log_grammar():
    excerpts = sorted(DATA.glob("*.panel.log"))
    assert excerpts, "no committed panel.log excerpt"
    for p in excerpts:
        lines = p.read_text(encoding="ascii").splitlines()
        assert lines, p
        assert measure.bad_log_lines(lines) == [], p
    gz = DATA / "l1s1-flown.panel.log.gz"
    if gz.exists():
        with gzip.open(gz, "rt", encoding="ascii") as f:
            assert measure.bad_log_lines(f.read().splitlines()) == []


def test_a_bad_line_fails_the_grammar(tmp_path):
    p = tmp_path / "bad.panel.log"
    good = (DATA / "mp04-m2.panel.log").read_text(encoding="ascii").splitlines()
    bad = good + ["99 FOO"]
    p.write_text("\n".join(bad) + "\n", encoding="ascii")
    lines = p.read_text(encoding="ascii").splitlines()
    assert measure.bad_log_lines(lines) == ["99 FOO"]


def test_each_record_type_is_accepted():
    ok = ["0 S 60 500 200 0 90", "1 EV key silence 100000", "2 IN 0 1",
          "3 D 0 0 1 X", "4 BZ 1", "5 LAMP 0", "6 STAMP", "7 END"]
    assert measure.bad_log_lines(ok) == []
    assert measure.bad_log_lines(["1 SX"]) == ["1 SX"]
    assert measure.bad_log_lines(["1 S60"]) == ["1 S60"]
