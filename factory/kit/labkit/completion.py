#!/usr/bin/env python3
r"""Did the emulated run finish? Ask before anything is judged.

A log that ends early contains nothing bad, so checks of the form "never" pass on it. A
validator therefore calls this first::

    run = run_renode(script.write(work / "run.resc"), work / "renode.log",
                     timeout_s=280, cpu_budget_s=180)
    ending = completion.judge(run, [
        TrustedLog("bus controller", work / "bc.log", boot=r"HALO_EV t=\d+ boot", end=r"HALO_EV t=\d+ end "),
        TrustedLog("plant", work / "n5.log", stamp=r"PHYS t=(\d+) ", within_s=1.5),
    ])
    code = ending.stop(results, CHECKS, OUT)
    if code is not None:
        return code            # 3 void, 1 the firmware ended the run

A run is complete when Renode ended by itself with exit code 0, the script came to its end
marker (so virtual time reached the planned end) and every trusted log has its own ending. A run
whose marker and logs are all there is complete also when the processor budget ran out after them.

Who ended an incomplete run (the first row that fits):

    a CPU abort on a participant machine, or the only machine  the firmware
    a CPU abort on any other machine                            the platform
    processor budget used up, and from some slice on every     the firmware
      slice cost over LATE_FACTOR times the dearest before it,
      together at least half the budget (``turned_dear``)
    processor budget used up, a participant machine above      the firmware
      ``awake`` at the last mark, or in every slice from some
      slice on, which cost at least half the budget
    processor budget used up at more than OVERDUE times the    the firmware
      plan (the script waits for something the firmware owes)
    processor budget used up, every busy share at or under     the platform
      the limit, at FAR_BEHIND of the plan or later
    processor budget used up before ``pace`` of the plan        the firmware
    processor budget used up, no time known from any log        the firmware
    processor budget used up at ``pace`` of the plan or later   the platform
    output limit reached                                        the firmware
    wall clock limit, crash, a signal, no end marker            the platform
    a trusted log is missing, or its node never booted          the platform
    a node the firmware cannot reach did not end                the platform
    a node the firmware can reach booted and did not end        the firmware

The firmware is blamed only on evidence it cannot share with the platform. Processor seconds are not
such evidence by themselves: a loaded host adds to them. The same firmware at the same seed used 148
and 179 s in two pods while five pods flew (UndaVerde uv14, 27 December 2026; factory/results/LEDGER.md,
"processor seconds are not the firmware's alone"). A firmware that never sleeps is a few seconds of
virtual time along when its budget is gone, so the verdict rests on that distance, which only a
``stamp`` log gives, and a run that stops near the budget is void. How much Renode writes does not
depend on the host; the last row holds because Renode is deterministic: the same image ends with the
starter and with the reference, so what differs is the firmware. Everything else is void.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from . import logs
from .results import Results

CHECK_ID = "run-completes"
TITLE = "The simulation runs to the end of its plan"
BECAUSE = "emulated run"
LATE_FACTOR = 5.0  # a loaded node adds at most a factor of 2 to processor seconds; a late loop adds far more
OVERDUE = 1.5  # a run that goes on so far past the time it is over with a right firmware waits for this one
FAR_BEHIND = 0.25  # a run that slept and came less far than this share of its plan was not slowed by the machine alone
SLOW = ("Firmware that never sleeps makes a simulation this slow, and so does one that reads the clock or a device "
        "register again and again between its sleeps.")
AWAKE = 0.5  # a processor busy above this share was awake and used the budget itself; a scenario whose own design is says more


@dataclass(frozen=True)
class TrustedLog:
    """How one trusted node's log ends. Both patterns match at the start of a complete line.

    ``end``: the node's own last line. Or, for a node without one, ``stamp``: a line it logs
    by its own clock whatever the firmware does, with the virtual time in group 1; the last must
    lie within ``within_s`` of the planned end. ``boot``: a line it logs before it hears the
    firmware; without it, any complete line counts. ``reached``: the firmware's output (bus,
    radio, pins) arrives at this node.
    """

    name: str
    path: Path | str
    end: str = ""
    stamp: str = ""
    within_s: float = 1.0
    unit_s: float = 1e-6
    boot: str = ""
    reached: bool = True

    def __post_init__(self) -> None:
        if bool(self.end) == bool(self.stamp):
            raise ValueError(f"{self.name}: give either end or stamp")
        if self.stamp and re.compile(self.stamp).groups < 1:
            raise ValueError(f"{self.name}: stamp needs the virtual time in group 1")


@dataclass
class Completion:
    """``cause`` is ``""`` (complete), ``"platform"`` or ``"firmware"``."""

    cause: str = ""
    text: str = ""
    reached_s: float | None = None
    planned_s: float | None = None
    evidence: list[str] = field(default_factory=list)
    slice_cpu: list[float] = field(default_factory=list)
    open_cpu: float | None = None
    slice_busy: dict[str, list[float]] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return not self.cause

    def stop(self, results: Results, remaining: Iterable[dict[str, Any]], output_dir: Path,
             **write: Any) -> int | None:
        """Record the ending. ``None``: judge the run. Otherwise the results are written and this
        is the exit code: 3 for the platform, 1 for the firmware (check ``run-completes``).

        ``remaining`` is the scenario's check table, as for ``Results.stop_after``.
        """
        facts = {"ended_early_by": self.cause, "last_trusted_event_s": self.reached_s, "planned_s": self.planned_s}
        if self.slice_cpu:
            facts.update(renode_slice_cpu=self.slice_cpu, renode_open_cpu=self.open_cpu,
                         renode_slice_busy=self.slice_busy)
        results.run_info(**{key: value for key, value in facts.items() if value not in ("", None, {})})
        if self.complete:
            results.check(CHECK_ID, TITLE, True, group="robustness", detail=self.text)
            return None
        rows = [row for row in remaining if row["id"] != CHECK_ID]
        if self.cause == "firmware":
            results.check(CHECK_ID, TITLE, False, group="robustness", detail=self.text, evidence=self.evidence,
                          at=self.reached_s,
                          hint="Look for a loop that polls a register or the clock, or prints, without sleeping, and for "
                               "what the firmware last sent before the other side stopped.")
            return results.stop_after(BECAUSE, rows, output_dir, **write)
        results.infrastructure_error(self.text, t=self.reached_s, events=self.evidence)
        results.check(CHECK_ID, TITLE, None, group="robustness", detail=self.text)
        results.not_judged(rows, "not judged: the emulated run did not finish")
        return results.write(output_dir, **write)


def _complete_lines(path: Path) -> list[str] | None:
    """Lines that end in a newline: the last one may have been cut while it was written."""
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    text = raw[: raw.rfind(b"\n") + 1].decode("utf-8", errors="replace")
    return [logs.ANSI_RE.sub("", line.replace("\r", "")) for line in text.split("\n")[:-1]]


def _problem(log: TrustedLog, planned_s: float | None) -> tuple[bool, str, float | None, list[str]]:
    """(booted, what is wrong or "", last own time stamp, last lines)."""
    lines = _complete_lines(Path(log.path))
    if not lines:
        return False, f"the {log.name} logged nothing", None, []
    tail = [f"{log.name}: {line}" for line in lines[-3:]]
    booted = not log.boot or any(re.match(log.boot, line) for line in lines)
    if log.end:
        ended = any(re.match(log.end, line) for line in lines)
        return booted, "" if ended else f"the {log.name} did not log its end", None, tail
    stamps = [found[1] for found in (re.match(log.stamp, line) for line in lines) if found]
    if not stamps:
        return booted, f"the {log.name} logged no time of its own", None, tail
    last = max(float(value) for value in stamps) * log.unit_s
    if planned_s is None:
        raise ValueError(f"{log.name}: stamp needs the planned end of the run")
    early = last < planned_s - log.within_s
    return booted, f"the {log.name} went silent at {last:.3f} s of {planned_s:g} s" if early else "", last, tail


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def turned_dear(slices: list[float], open_cpu: float, budget: float) -> int | None:
    """After how many finished slices the run turned dear for good; ``None`` when it did not.

    From there on every finished slice cost more than ``LATE_FACTOR`` times the dearest one before, and all of
    it with the open stretch at least half the budget. With nothing finished after that point the open stretch
    itself must be that dear. A loop rarely begins at a mark and rarely fits one slice: TurnKeeper's resets from
    5.3 s on cost 16 s in the slice they began in and 26 s in the open one, of a budget of 50 (bn11rev-l1).
    The first slice carries Renode's start and is the dearest of most runs; it is left out of the comparison
    as soon as another stands before the point (1.17.0; until then two others were asked for, and GhostTag's
    resets from the third slice on, 10.8, 2.2, 12.7, 18.4, 23.1 s and so on, were void each time). The slice
    the loop began in may be neither cheap nor dear (1.15.0): VoltChain's went from 24 to 90 to 213 s a slice,
    of a budget of 860, and every such run was void.
    """
    for count in range(1, len(slices) + 1):
        dearest = max(slices[1:count] or slices[:1])
        after = slices[count:] or [open_cpu]
        late = sum(slices[count:]) + open_cpu
        if dearest > 0 and min(after) > LATE_FACTOR * dearest and late >= 0.5 * budget:
            return count
    # The slice a loop began in is part cheap, part dear. When its own price is under the factor and yet so high that the
    # slices after it are not five times as dear, it hides the step: leave that one slice out of both sides.
    for count in range(1, len(slices)):
        dearest = max(slices[1:count] or slices[:1])
        after = slices[count + 1:] or [open_cpu]
        late = sum(slices[count:]) + open_cpu
        if dearest > 0 and min(after) > LATE_FACTOR * dearest and late >= 0.5 * budget:
            return count
    return None


def fell_awake(shares: list[float], slices: list[float], open_cpu: float, budget: float, awake: float) -> int | None:
    """After how many finished slices the processor slept no more; ``None`` when it did not stay awake.

    Every later finished slice is above ``awake``, and all of it with the open stretch cost at least half the budget.
    Where an awake slice is less than ``LATE_FACTOR`` times as dear as a sleeping one, only this tells the loop.
    """
    count = len(shares)
    while count and shares[count - 1] > awake:
        count -= 1
    if len(shares) != len(slices) or count == len(shares) or sum(slices[count:]) + open_cpu < 0.5 * budget:
        return None
    return count


def judge(run: dict[str, Any], trusted: Iterable[TrustedLog], *, planned_s: float | None = None,
          pace: float = 0.5, participants: str | None = None, awake: float = AWAKE) -> Completion:
    """Judge the ending of one Renode process.

    ``run`` is what ``run_renode`` returned (or its JSON file, loaded); ``reached_seconds``, when the
    script wrote pace marks, counts beside the trusted logs' stamps. ``planned_s`` is needed only
    when the script's end marker does not name the time. A run stopped at its processor budget is the
    firmware's when it had reached less than ``pace`` of the planned time. ``participants`` is a
    regular expression (fullmatch) of the machines that run the participant's firmware: a CPU abort
    on one of them, or on the only machine, is the firmware's; on another machine it is the
    platform's. ``awake`` is the busy share above which a processor counts as awake: more than any accepted
    design has in a slice. A run of several flights or segments is judged once per process; stop at the first
    that is not complete.
    """
    trusted = list(trusted)
    if not trusted:
        raise ValueError("name at least one trusted log: Renode's word alone does not show what the nodes did")
    planned = run.get("planned_seconds") if planned_s is None else planned_s
    states = [(log, *_problem(log, planned)) for log in trusted]
    times = [state[3] for state in states if state[3] is not None]
    reached_seconds = run.get("reached_seconds")
    if isinstance(reached_seconds, (int, float)) and not isinstance(reached_seconds, bool):
        times.append(reached_seconds)
    reached = round(max(times), 6) if times else None
    where = "" if reached is None else f" at about {reached:.1f} s" + (f" of {planned:g} s" if planned else "")

    slices = run.get("slice_cpu")
    open_cpu = run.get("open_cpu")
    if not (isinstance(slices, list) and slices and all(_number(value) for value in slices) and _number(open_cpu)):
        slices, open_cpu = [], None

    def ending(cause: str, text: str, evidence: Iterable[str] = ()) -> Completion:
        return Completion(cause, text, reached, planned, list(evidence), list(slices), open_cpu,
                          dict(run.get("slice_busy") or {}))

    abort = run.get("cpu_abort")
    if isinstance(abort, dict):
        machine, pc = abort.get("machine", ""), abort.get("pc", "?")
        line = abort.get("line", "")
        if not machine or (participants is not None and re.fullmatch(participants, machine)):
            return ending("firmware",
                          f"the simulation stopped{where}: the code jumped to {pc}, where the chip has neither RAM "
                          "nor flash. A function pointer that was never set, a return address overwritten by a stack "
                          "that is too small, or an array written past its end can leave the code there.",
                          [line] if line else ())
        return ending("platform",
                      f"the trusted machine {machine} stopped{where}: it jumped to {pc}, where the chip has neither "
                      "RAM nor flash", [line] if line else ())

    busy_stop = run.get("busy_exceeded")
    if isinstance(busy_stop, dict):
        machine = str(busy_stop.get("machine", ""))
        share = float(busy_stop.get("share", 0.0))
        at = float(busy_stop.get("at", 0.0))
        limit = run.get("busy_limit")
        limit_pct = f"{round(float(limit) * 100, 1):g} %" if isinstance(limit, (int, float)) else "the limit"
        share_pct = f"{round(share * 100, 1):g}"
        stopped_at = f"at {at:.1f} s" + (f" of {planned:g}" if planned else "")
        # Nobody named: the one machine whose instructions are counted is the participant's.
        ours = len(run.get("busy") or ()) < 2 if participants is None else re.fullmatch(participants, machine)
        if not machine or ours:
            return ending("firmware",
                          f"the simulation was stopped {stopped_at}: until then this firmware kept the processor of "
                          f"{machine or 'the only machine'} busy {share_pct} % of the time, the limit is {limit_pct}. "
                          "It has to sleep or wait for an event when there is nothing to do; a loop that polls never "
                          "lets the processor sleep.")
        return ending("platform",
                      f"the simulation was stopped {stopped_at}: the trusted machine {machine} kept its processor busy "
                      f"{share_pct} % of the time, the limit is {limit_pct}")

    wrong = [state for state in states if state[2]]
    over = bool(run.get("cpu_exceeded"))
    if over and (wrong or not run.get("end_reached")):
        used = (f"the simulation was stopped{where}: with this firmware it used {run['cpu_seconds']:.0f} s of "
                f"processor time, the limit is {run['cpu_budget_seconds']:.0f} s.")
        last_mark = run.get("last_mark_s")
        budget = run.get("cpu_budget_seconds")
        count = None
        if slices and _number(budget) and _number(last_mark):
            count = turned_dear(slices, open_cpu, budget)
        if count is not None:
            step = last_mark / len(slices)
            since = step * count
            late = sum(slices[count:]) + open_cpu
            if count == len(slices):
                then = f"then {late:.0f} s without getting {step:.3g} s further"
            else:
                then = f"then {late:.0f} s for the next {max(reached or 0.0, last_mark) - since:.1f} s"
            return ending("firmware",
                          f"the simulation was stopped{where}: until {since:.1f} s it had used "
                          f"{sum(slices[:count]):.0f} s of processor time, {then}. From there on the firmware did "
                          "something over and over that hardly lets virtual time pass: it resets itself again and "
                          "again, it lives in an interrupt or a fault that comes back at once, or it polls in a loop "
                          "with k_yield() and never sleeps.")
        busy = run.get("busy")
        busy_last = run.get("busy_last")
        limit = run.get("busy_limit")
        if isinstance(busy, dict):
            shares = []
            for machine, value in busy.items():
                if not isinstance(value, (int, float)) or isinstance(value, bool):
                    continue
                if participants is not None:
                    if re.fullmatch(participants, str(machine)):
                        shares.append((float(value), str(machine)))
                elif len(busy) == 1:
                    shares.append((float(value), str(machine)))
            if shares and max(shares)[0] > awake:
                share, machine = max(shares)
                share_pct = f"{round(share * 100, 1):g}"
                return ending("firmware",
                              f"{used} The firmware was awake and used the budget itself: its processor was busy "
                              f"{share_pct} % of the time. The budget has room for every accepted design on a loaded "
                              "machine, so a run that was awake and used it up is not the machine's fault.")
        per_slice = run.get("slice_busy")
        if isinstance(per_slice, dict) and slices and _number(budget) and _number(last_mark):
            for machine, row in sorted(per_slice.items()):
                ours = len(per_slice) == 1 if participants is None else re.fullmatch(participants, str(machine))
                if not ours or not isinstance(row, list) or not all(_number(value) for value in row):
                    continue
                count = fell_awake(row, slices, open_cpu, budget, awake)
                if count is not None:
                    since = last_mark / len(slices) * count
                    share_pct = f"{round(sum(row[count:]) / len(row[count:]) * 100, 1):g}"
                    return ending("firmware",
                                  f"{used} Until {since:.1f} s the firmware slept between its events. From there on the "
                                  f"processor of {machine} was busy {share_pct} % of the time and used "
                                  f"{sum(slices[count:]) + open_cpu:.0f} s of the budget: something after that moment "
                                  "polls in a loop and never sleeps.")
        if reached is not None and planned and reached > OVERDUE * planned:
            return ending("firmware",
                          f"{used} With a firmware that does its part the run is over at about {planned:.1f} s. This one "
                          "went on, because something it still had to do never came, until the budget was used up.")
        # A limit of 1 or more is none: a scenario sets it to have the marks alone, and no share is above it.
        if isinstance(busy, dict) and isinstance(limit, (int, float)) and not isinstance(limit, bool) and limit < 1:
            values = [value for value in busy.values() if isinstance(value, (int, float)) and not isinstance(value, bool)]
            if isinstance(busy_last, dict):
                values += [value for value in busy_last.values()
                           if isinstance(value, (int, float)) and not isinstance(value, bool)]
            if values and all(value <= limit for value in values):
                if reached is not None and planned and reached < FAR_BEHIND * planned:
                    return ending("firmware",
                                  f"{used} Less than a quarter of the run was reached, though the processor was busy only "
                                  f"{round(max(values) * 100, 1):g} % of the time. A loaded grading machine makes a run "
                                  "about twice as slow at most, so it is something this firmware does that is dear to "
                                  "simulate: a loop that reads a device register or the clock again and again (also a "
                                  "short one, with interrupts locked), or an interrupt that comes back at once.")
                return ending("platform", f"{used} Every share of the processor at the pace marks was at or under "
                                          f"{round(limit * 100, 1):g} %, so the firmware did sleep: the grading machine "
                                          "was busy: run it again. If this happens every time, your firmware keeps the "
                                          "processor busy somewhere.")
        if reached is None or not planned:
            return ending("firmware", f"{used} {SLOW} No trusted "
                                      "log says how far of its plan the run had come.")
        if reached < pace * planned:
            return ending("firmware", f"{used} {SLOW}")
        return ending("platform", f"{used} It had come {pace:.0%} of its plan or further, so the grading machine was "
                                  "probably busy: run it again. If this happens every time, your firmware keeps the "
                                  "processor busy somewhere.")
    if run.get("output_exceeded"):
        return ending("firmware",
                      f"the simulation was stopped{where}: with this firmware it wrote more than "
                      f"{run['output_limit_mib']:g} MiB of logs, most of it {run['output_exceeded']}. Firmware that keeps "
                      "writing to an address or register the chip does not have gets a warning line for every "
                      "access, and firmware that prints without a pause fills its console log.")
    if run.get("timed_out"):
        return ending("platform", f"Renode was stopped by the wall clock limit after {run.get('wall_seconds')} s{where}, "
                                  f"with {run.get('cpu_seconds')} s of processor time used")
    if run.get("exit_code") != 0 and not over:  # over: the end was reached before the budget's kill
        return ending("platform", f"Renode ended with exit code {run.get('exit_code')}{where}")
    if not run.get("end_reached"):
        why = "the script has no end marker" if run.get("end_reached") is None else "the script stopped before its end marker"
        return ending("platform", f"Renode ended, but {why}{where}")
    for log, booted, text, _last, tail in wrong:
        if not booted or not log.reached:
            return ending("platform", text + (", and this firmware cannot reach it" if booted else ""), tail)
    if wrong:
        text = "; ".join(state[2] for state in wrong)
        return ending("firmware", f"{text}. With other firmware it does, so something this firmware sent or did not send stopped it",
                      [line for state in wrong for line in state[4]])
    return ending("", f"Renode reached {planned:g} s" if planned else "Renode reached the planned end")
