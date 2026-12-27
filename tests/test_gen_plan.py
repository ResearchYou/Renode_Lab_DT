"""The bench's plan against the host model's draw, three seeds."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted/tools"))
import gen_plan  # noqa: E402

watch = gen_plan.model()


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_plan_is_the_models_draw(seed):
    drawn, plan = watch.draw(seed, 2), gen_plan.plan_of(seed, 2)
    assert plan["w_us"] == drawn["w_us"] and len(plan["lives"]) == len(drawn["lives"])
    for n, (got, want) in enumerate(zip(plan["lives"], drawn["lives"])):
        assert (got["kind"], got["t_f"], got["site"], got["code"], got["cut"]) == (
            want["kind"], want["t_f"], want["site"], want["code"], want["cut"])
        assert got["worker"] == want["job"] and got["id"] == want["ids"][want["job"] - 1]
        assert got["ack_us"] == (want["ack_us"] if watch._held(drawn, n) else None)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_worker_has_one_job_at_a_time(seed):
    for life in gen_plan.plan_of(seed, 2)["lives"]:
        for worker in (1, 2, 3):
            jobs = sorted((t, d) for t, d, w, _ in life["jobs"] if w == worker)
            assert all(a + d + watch.JOB_GAP_US <= b for (a, d), (b, _) in zip(jobs, jobs[1:]))
        if life["kind"] in ("illegal_t", "panic", "overflow", "hang"):
            assert all(t + d + watch.JOB_GAP_US <= life["t_f"]
                       for t, d, w, _ in life["jobs"] if w == life["worker"])


def test_plan_text_is_complete():
    text = gen_plan.text_of(gen_plan.plan_of(1, 2))
    assert text.startswith("PUMPPLAN 1\n") and text.endswith("END\n")
