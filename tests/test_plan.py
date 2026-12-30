"""gen_plan.py against parti.draw: the bench's text and the JSON say the same plan."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_plan  # noqa: E402

parti = gen_plan.parti


@pytest.mark.parametrize("level, seed", ((1, 1), (1, 2), (1, 3), (2, 1), (2, 2)))
def test_written_plan_is_the_drawn_plan(tmp_path, level, seed):
    args = ["--level", str(level), "--seed", str(seed), "--out", str(tmp_path / "p")]
    assert gen_plan.main(args) == 0
    plan = parti.draw(level, seed)
    assert gen_plan.from_json((tmp_path / "p.json").read_text()) == plan
    rows = [r.split() for r in (tmp_path / "p.txt").read_text().splitlines()]
    head = {r[0]: r[1] for r in rows if r[0] != "job"}
    assert head == {"PSPLAN": "1", "level": str(level), "seed": str(seed), "secret": str(plan.secret),
                    "end": str(plan.end)}
    jobs = [r for r in rows if r[0] == "job"]
    assert len(jobs) == len(plan.jobs)
    for row, job in zip(jobs, plan.jobs):
        jid, at, kind, temp, setp, c0, c1, sleep, value, release = map(int, row[1:])
        assert (jid, at, gen_plan.KINDS[kind]) == (job.jid, job.at, job.kind)
        assert (temp, setp, c0, c1, sleep, value) == (job.temp, job.setp, job.c0, job.c1,
                                                      job.sleep, job.value)
        assert release == (job.kind == "release")


def test_kind_names_are_the_benchs():
    """PartiBench.cs maps the codes to these names, plugin.c switches on the codes."""
    text = (ROOT / "trusted" / "renode" / "PartiBench.cs").read_text()
    block = text[text.index("JobKinds = {"):]
    block = block[: block.index("};")]
    assert tuple(x.strip(' "\n') for x in block.split("{")[1].split(",")) == gen_plan.KINDS
