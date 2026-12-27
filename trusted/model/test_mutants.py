"""The audit of the mutants: on seeds 1 and 2 each does what its name says, the rest of the run is
alive (analysis accepted, 90 % of the reference's releases started) unless the fault itself says
otherwise, and its named check fails."""
from functools import lru_cache

import pytest

import cage as c

SEEDS = (1, 2)
ANALYSIS_IS_THE_FAULT = {"rta_one_round", "rta_without_own_cost", "rta_floor", "rta_period_order",
                         "unschedulable_accepted", "utilisation_test", "table_hard_coded"}
# the description implies that releases stop or that there are fewer of them
FEWER = {"job_never_yields", "job_never_yields_l2", "table_hard_coded", "counts_steps_only",
         "rta_period_order",    # it refuses the good table
         "relative_sleep",      # every period is longer by the work and a tick
         "flag_set_never_aborted", "aborted_never_created_again", "created_again_at_the_same_release",
         "created_in_the_interrupt_handler", "budget_enforced_on_one_job", "emergency_drops_critical",
         "statistics_read_in_a_handler"}
ORDER = {"priority_by_period", "priority_reversed", "priority_by_budget", "one_thread_table_order",
         "all_one_priority"}
# the fault moves the table changes (a spurious or a missing overrun or command), so the emergency
# table drops more releases than the reference's; the critical job, never dropped, is still counted
MODE = {"budget_as_wall_time", "cut_at_deadline", "cut_one_step_early", "window_never_expires",
        "window_trips_one_early", "command_ignored", "never_returns", "cut_a_tick_early",
        "ticks_without_the_extra_one", "switch_hooks_without_the_extra_tick", "cut_by_wall_time",
        "cut_two_ticks_early"}
ROWS = [(level, pol, check) for level, ms in ((1, c.MUTANTS_L1), (2, c.MUTANTS_L2), (3, c.MUTANTS_L3))
        for pol, _, check in ms]


class Run:
    def __init__(self, level, seed, pol):
        self.plan = c.draw(seed, level)
        self.tr = c.simulate(self.plan, pol)
        self.verdicts, self.measures = c.evaluate(self.tr, self.plan)
        self.begins = [(j, n) for _, j, n in self.tr.begins]
        self.began = set(self.begins)
        self.at = {(j, n): t for t, j, n in self.tr.begins}
        self.steps = {}
        for j, n, _, count, _, _ in self.tr.segments:
            self.steps[(j, n)] = self.steps.get((j, n), 0) + count
        self.spins = {}
        for j, n, _, count, _ in self.tr.spins:
            self.spins[(j, n)] = self.spins.get((j, n), 0) + count
        self.ids = self.plan.ids
        self.t0 = (self.tr.start or 0) + 2 * c.TICK_US

    def period(self, j):
        return self.plan.table.period[j] * c.TICK_US

    def lag(self, j, n):
        return self.at[(j, n)] - self.t0 - n * self.period(j)

    def count(self, j):
        return sum(1 for a, _ in self.began if a == j)

    def short(self):
        """Behaving releases that started and did not finish, the run's last second apart."""
        return [k for k in self.began if k not in self.plan.faults and self.at[k] < 19_000_000
                and self.steps.get(k, 0) < self.plan.need_of(*k)]

    def cut_keys(self):
        return sorted((k for k in self.plan.faults if k in self.began), key=self.at.get)


@lru_cache(maxsize=None)
def reference(level, seed):
    return Run(level, seed, c.Policy())


def top(r):
    return c.dm_order(r.plan.table.deadline)[0]


def says(name, r, ref):
    """What the mutant's name claims, seen in its own run."""
    status, control, alarm = (r.ids[x] for x in (c.STATUS, c.CONTROL, c.ALARM))
    over = r.plan.faults
    if name == "relative_sleep":      # keeps releasing all the run, ever later
        return all(max(r.at[k] for k in r.began if k[0] == j) > 18_000_000 for j in range(4)) \
            and r.lag(top(r), max(n for j, n in r.began if j == top(r))) > 2000
    if name == "one_tick_late":
        return 450 < r.lag(top(r), 0) < 700
    if name == "grid_from_boot":
        j = top(r)
        return all((r.at[(a, n)] + 400) % r.period(j) < 800 for a, n in r.began if a == j and n > 0)
    if name == "first_release_skipped":
        return all((j, 0) not in r.began and (j, 1) in r.began for j in range(4))
    if name in ORDER:                 # the right analysis, the wrong thread priorities
        return [a[1:] for a in r.tr.analyses] == [a[1:] for a in ref.tr.analyses] \
            and r.measures.get("lower_steps", 0) > c.LOWER_STEPS
    if name in ("rta_one_round", "rta_without_own_cost", "rta_floor", "rta_period_order"):
        return [a[1:] for a in r.tr.analyses] != [a[1:] for a in ref.tr.analyses]
    if name in ("unschedulable_accepted", "utilisation_test"):
        return len(r.tr.analyses) == 1 and r.tr.analyses[0][4] == 1
    if name == "table_hard_coded":
        example = c.Table(c.EXAMPLE_PERIOD, c.EXAMPLE_DEADLINE, c.EXAMPLE_BUDGET, [48, 160, 180, 0], 2)
        return list(r.tr.analyses[0][3]) == example.resp()
    if name == "status_job_not_started":
        return r.count(status) == 0 and all(r.count(j) == ref.count(j) for j in range(4) if j != status)
    if name == "step_after_done":
        return r.tr.extra >= 0.9 * ref.count(status)
    if name.startswith("job_never_yields"):
        return r.tr.flood and len(r.began) < 0.5 * len(ref.began)
    if name.startswith("report_loop"):
        return r.tr.flood
    if name == "no_budget_enforcement":
        return any(r.steps.get(k) == over[k] for k in r.cut_keys())
    if name in ("budget_as_wall_time", "cut_at_deadline"):
        b = r.plan.table.budget
        return any(not b[k[0]] <= r.steps.get(k, 0) <= b[k[0]] + c.ALLOW_STEPS for k in r.cut_keys()) \
            or bool(r.short())
    if name == "cut_one_step_early":
        return all(r.steps[k] == r.plan.table.budget[k[0]] - 1 for k in r.cut_keys())
    if name == "next_release_lost":
        return any((j, n + 1) not in r.began and (j, n + 1) in ref.began for j, n in r.cut_keys())
    if name == "next_release_shifted":
        j, n = r.cut_keys()[0]
        return r.lag(j, n + 1) > 1000
    if name == "overrun_not_reported":
        return not r.tr.ovr and bool(r.cut_keys())
    if name == "overrun_wrong_release":
        return bool(r.tr.ovr) and all((j, n + 1) in over for _, j, n in r.tr.ovr)
    if name == "late_release_skipped":
        return any(k not in r.began and k not in over for k in ref.began)
    if name == "late_release_run_twice":
        return len(r.begins) > len(r.began)
    if name in ("window_never_expires", "window_trips_one_early", "never_returns"):
        return bool(ref.began - r.began)          # releases the emergency table drops
    if name == "command_ignored":     # no return either: it stays in the emergency table
        return bool(ref.began - r.began)
    if name in ("overruns_never_trip", "emergency_keeps_status"):
        return any(j == status for j, _ in r.began - ref.began)
    if name == "emergency_drops_critical":
        return any(j == alarm for j, _ in ref.began - r.began)
    if name == "emergency_same_period":
        return any(j == control for j, _ in r.began - ref.began)
    if name == "switch_restarts_threads":
        return bool(r.short()) or bool(ref.began - r.began)
    if name == "switch_restarts_grid":
        return any(abs(r.lag(j, n)) > 1000 and abs(ref.lag(j, n)) < 1000 for j, n in r.began & ref.began)
    if name == "miss_not_reported":
        return not r.tr.miss and bool(ref.tr.miss)
    if name == "cut_reported_as_miss":
        return set(r.cut_keys()) <= {(j, n) for _, j, n in r.tr.miss}
    if name == "counts_steps_only":
        return r.spins[r.cut_keys()[0]] > 100
    if name == "flag_set_never_aborted":
        t, j, n = r.tr.ovr[0]
        return any(a == j and b == n and first + (count - 1) * dt > t + 2000
                   for a, b, first, count, dt in r.tr.spins)
    if name in ("cut_a_tick_early", "cut_two_ticks_early", "ticks_without_the_extra_one", "switch_hooks_without_the_extra_tick",
                "cut_by_wall_time"):
        return bool(r.short())
    if name == "statistics_read_in_a_handler":   # it stops before the first release
        return r.tr.start is not None and not r.began
    if name == "aborted_never_created_again":
        j, n = r.cut_keys()[0]
        return max(b for a, b in r.began if a == j) == n
    if name == "created_again_at_the_same_release":
        return r.begins.count(r.cut_keys()[0]) > 1
    if name == "created_again_one_release_late":
        return all((j, n + 1) not in r.began for j, n in r.cut_keys())
    if name == "cut_not_reported":
        return not r.tr.ovr and len(r.cut_keys()) == len(ref.cut_keys())
    if name == "created_in_the_interrupt_handler":
        return len(r.cut_keys()) == 1 and max(r.at.values()) <= r.at[r.cut_keys()[0]] + 1_000_000
    if name == "budget_enforced_on_one_job":
        return any(r.spins.get(k, 0) > 1000 for k in r.cut_keys() if k[0] != control)
    raise AssertionError(f"no claim written for {name}")


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("level,pol,check", ROWS, ids=[f"L{lv}-{p.name}" for lv, p, _ in ROWS])
def test_mutant_does_what_its_name_says(level, pol, check, seed):
    ref, r = reference(level, seed), Run(level, seed, pol)
    assert r.verdicts[check] == "fail"
    assert says(pol.name, r, ref)
    if pol.name not in ANALYSIS_IS_THE_FAULT:
        assert r.verdicts["analysis"] == "pass"
    if pol.name not in FEWER:
        alarm = r.ids[c.ALARM]
        assert r.count(alarm) >= 0.9 * ref.count(alarm)
        if pol.name not in MODE:
            assert len(r.began) >= 0.9 * len(ref.began)


@pytest.mark.parametrize("seed", SEEDS)
def test_relative_sleep_is_alive_across_the_table_changes(seed):
    """A level 1 fault at level 2: a release the table does not owe must not end the job."""
    plan = c.draw(seed, 2)
    tr = c.simulate(plan, next(p for p, _, _ in c.MUTANTS_L1 if p.name == "relative_sleep"))
    assert {j for t, j, _ in tr.begins if t > 17_000_000} == set(range(4))
