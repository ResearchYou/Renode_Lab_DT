# labkit

Shared helpers for lab scenarios: one machine-readable result format (`results.json`), one
self-contained HTML report every scenario and the IDE panel can show, log parsing and a small
Renode monitor-script builder. Standard-library Python only; install it into the base image at
`/opt/labkit` and `import labkit` from harness code (never from participant paths).

## results.json (`schema: "labkit.results/1"`)

| Field | Meaning |
| --- | --- |
| `scenario` | `{id, title, variant}`. `id` is lowercase `[a-z0-9_-]`, at most 64 characters. |
| `generated_at` | UTC timestamp of `write()`. |
| `passed` | True only if the build did not fail, every required check passed, and the run is not void. |
| `void` | True when the validator's own instrument failed and the run could not be judged. A void run is neither a pass nor a fail. |
| `verdict` | `"pass"`, `"fail"` or `"void"`. Readers that predate `verdict` can fall back to `passed`/`void`. |
| `infrastructure_error` | Present on a void run: `{text, t, events}` (the failure message, its virtual time if known, and the log lines around it). |
| `score` | `{earned, possible, percent}` over the weights of judged checks (a not-judged check counts neither for nor against); `percent` is 0.0 with no checks. |
| `summary` | `"N of M points"` plus the build failure or required-failure counts; on a void run, that the platform could not judge the run, that it does not count, and what to send the instructor (the text and the run id). |
| `run_id` | Present when known (`Results(..., run_id=...)`, `run_info(run_id=...)` or `LAB_RUN_ID` from the platform): the platform run id to quote to the instructor. |
| `build` | `{ok, seconds, warnings, errors, first_error, log_tail}` from the compiler log. `first_error` is the first `error:` with its source, caret and `note:` lines (at most 12), or up to six lines around an `undefined reference`, or what the failed step printed; the last lines of gcc and west, which only say that the build failed, do not count; `[]` when the build passed or nothing matched. |
| `run` | Free-form `run_info(**fields)` data, e.g. `virtual_seconds`, `renode_exit`. |
| `checks` | `[{id, title, group, passed, weight, required, detail, evidence, hint}]`, plus `expected`, `actual`, `at` and `see` where the validator gave them; `group` is one of `build`, `functional`, `timing`, `robustness`, `safety`, `security`, `efficiency`; `passed` is `null` for a check that could not be judged. |
| `not_run` (in a check) | `true` when an earlier stage was red and the emulated run did not happen (`stop_after`), or when the check's situation never came up in a run that failed elsewhere (`not_shown`, 1.14.0). `passed` is `null`; the weight stays in `score.possible`. |
| `metrics` | `[{name, value, unit, group, target}]`. |
| `series` | `[{id, title, x_label, y_label, step, points, bands}]`; at most 2000 downsampled points. |
| `windows` | Only when the validator called `window(...)`: `[{label, start, end, checks, detail}]` in virtual seconds. |
| `previous` | Only when an earlier run was given: what changed since (`comparable`, `reason`, `fixed`, `broken`, `still_failing`, `metrics`, `draw_changed`, scores). Display only. |
| `timeline` | `[{t, source, level, text}]` sorted by `t`; above 500 events the middle is summarised. |
| `logs` | `[{name, path, missing, tail}]`; tails are cut to 400 characters per line. |
| `task` | Only when the validator called `baseline([...])`: `{baseline_ids, unknown_baseline_ids, checks_passed, checks_total, points_earned, points_possible, percent, regressions}`. Counts the checks the untouched starter does not pass; `regressions` are checks the starter passed and this firmware does not. Each check then also carries `in_starter`. `score` and `passed` are unchanged. |

## Usage in a validator

```python
#!/usr/bin/env python3
from pathlib import Path
from labkit import Results

def main() -> int:
    out = Path("/workspace/output")
    results = Results("stm32-modbus-water-plant", "Water plant")
    results.build(True, seconds=12.3, log_path=out / "build.log")
    results.check("crc", "Frames carry a valid CRC-16", crc_ok, weight=2,
                  detail=f"{valid}/{total} frames", hint="Modbus CRC starts at 0xFFFF.")
    results.check("watchdog", "Watchdog resets a hung PLC", wd_ok, group="safety", required=False)
    results.metric("poll_period_ms", mean_ms, unit="ms", group="timing", target="<= 110")
    results.series("tank", "Tank level", samples, x_label="virtual time (s)", y_label="cm")
    results.event(0.123, "plc", "boot")
    results.log("PLC UART", out / "plc-uart.log")
    results.run_info(virtual_seconds=10.0, renode_exit=0)
    return results.write(out)
```

**Void runs and not-judged checks.** A validator must never turn its own failure into a
pass or into a fail. When the validator's instrument failed (for example a replay that
disagrees with the trusted log), record the affected checks as not judged
(`results.check("thermal", "No module above 60 degC", None, detail="not judged: ...")`) and
mark the run void with `results.infrastructure_error(text, t=..., events=[...])`. The run
writes `void: true`, `verdict: "void"` and `passed: false`, and `write()` returns exit code
3. Not-judged checks show as "not judged" in the report and count neither for nor against
score, task progress, baseline comparison or regressions.

**A red build or host suite ends the run.** Of 170 failed persona runs, 56 already had a red
build or host suite and still ran the whole emulation. `stop_after` writes the results at that
point; the other checks say "not run because the build failed", and the exit code is 1:

```python
if not suite.check(results, "host-suite", "Host suite"):
    return results.stop_after("host suite", CHECKS, out)   # CHECKS: [{"id":, "title":, ...}]
```

**A run that ended early is not judged.** Its logs hold nothing bad, so checks of the form "never"
pass. `run_renode(..., timeout_s=280, cpu_budget_s=180)` stops Renode at a wall clock limit or at a
processor budget and looks for the end marker of `Resc.finish()`; `labkit.completion.judge` adds how
each trusted log ends; `stop` returns `None` (judge the run), 3 or 1:

| What ended the run | Verdict |
|---|---|
| the processor budget (three times what the reference needs), before half of the planned time, or with no time known | failed check `run-completes` |
| the processor budget, at half of the planned time or later (`pace`) | void |
| the processor budget, when from some slice on every slice cost more than `LATE_FACTOR` (5.0) times the dearest one before it, together at least half the budget (`turned_dear`, 1.11.0; 1.10.0 looked at the open stretch alone; since 1.15.0 the slice the loop began in may cost anything) | failed check `run-completes`: the firmware loops without letting virtual time pass |
| the processor budget, with a participant machine busy above `AWAKE` (0.5) at the last mark (1.10.0) | failed check `run-completes`: the firmware was awake and used the budget itself |
| the processor budget, with a participant machine above `awake` in every slice from some slice on, which cost at least half the budget (1.12.0) | failed check `run-completes`, with the moment from which it no longer slept |
| the output limit (64 MiB of logs, since 1.6.1) | failed check `run-completes` |
| a busy share above `busy_limit` at a pace mark (1.9.0) | failed check `run-completes` |
| the processor budget at more than 1.5 times the planned time (`OVERDUE`, 1.14.0) | failed check `run-completes`: the script waits for something the firmware never did |
| the processor budget with every `busy` and `busy_last` share at or under the limit (1.9.0), at a quarter of the planned time or later (`FAR_BEHIND`, 1.13.0) | void (the grading machine was busy: run it again) |
| the same before a quarter of the planned time (1.13.0) | failed check `run-completes`: what the firmware does is dear to simulate |
| a jump to an address with neither RAM nor flash (Renode: `CPU abort`) on the only machine or one that `participants=` names | failed check `run-completes` |
| the same on any other machine | void, naming the machine |
| the wall clock limit, a crash, a signal, no end marker | void |
| a trusted node that never booted, or that the firmware cannot reach, did not end | void |
| a trusted node the firmware can reach booted and did not end | failed check `run-completes` |

A script can make its own pace marks: `Resc.run_for(seconds, marks=N)` splits the run into N exact
slices and has the monitor append `LABKIT-AT <token> at=<virtual seconds>` to the proof file after
each slice but the last. `run_renode` then reports `reached_seconds` (0.0 if no mark was reached),
and `completion.judge` counts it as a time beside the trusted logs' stamps for the budget rule.
When at least one mark was read, `run_renode` also reports the processor time of each finished slice
(`slice_cpu`, in order and rounded to 3 s; two marks seen in one 0.1 s look share that look's time on
the first and put 0 on the others), the virtual time of the last mark (`last_mark_s`) and the
processor time from the last mark to the end (`open_cpu`). These three keys are absent for a script
without marks or an old run.json.
Marks are opt-in: `marks=0` leaves a script byte for byte as before. The script must have set its
quantum first: every mark lies on a whole number of quanta, because a slice that ends between two
quanta gives another run. A script written by hand takes the same lines from
`paced_run(seconds, marks=N, quantum_s=Q, token=mark_token())`, with one token for the whole script, and
`pace_mark(token)` where it wants a mark of its own.

Processor seconds are not the firmware's alone: a loaded host adds to them (148 and 179 s for the same
firmware and seed in two pods), so a stop near the budget voids, which needs a `stamp` log. Give
each node a line it logs by its own clock; the starter must pass `run-completes`, so it belongs in
`baseline`. Shell entrypoints: `python3 -P -m labkit.resc run RESC LOG --timeout S --cpu-budget S --out
run.json`.

**Repeated void runs.** Call `results.firmware(elf)`. `results.json` then has `firmware.sha256` and,
with the earlier results given, `voids` (a count per binary). The second void run of the same binary
adds the finding `void-repeated` to `findings`, the report and the log. The verdict stays void: the
instructor decides. The earlier file may be one the participant can edit, so a platform that
limits retries counts `firmware.sha256` in its own archive.

**A power cut.** `machine Reset` keeps the RAM. `script.power_cut(machine, ram_fill(dir))` resets and
overwrites both RAMs of the STM32F4 with 0xA5 (`regions=` for another chip). From a hook in the
middle of a `RunFor`, use `script.reset_macro(elf, *ram_fill(dir))`: Renode runs that macro on every
reset, so there a software or watchdog reset loses the RAM too, which hardware does not do.

**Participant code in the grading container.** `labkit.sandbox` builds and runs it as another
user, `labkit.hostjudge` judges a host suite from outside its process: see
[SANDBOX.md](SANDBOX.md).

**Run time.** Which start of Renode needs one CPU instead of two, who may lift its hold to real time
(`Resc.lift_realtime_hold`) and what each scenario changes: see [RUNTIME.md](RUNTIME.md).

**Trusted firmware built once.** `labkit.prebuilt save` keeps a trusted ELF at image build, `take`
checks sources, toolchain, options and file rights in the run and refuses with exit code 3 (void).

**New in 1.6.0.** `run_renode` and `labkit.resc run` start Renode with `--plain` and standard input held
open. What an owner does:

1. Nothing in the code, unless it parses colour codes or the monitor prompt of the console log. Then
   `args=COLOUR_CONSOLE_ARGS`, or `--no-plain` on the command line, is the start of 1.5.0. Code that asked
   for `--plain` and `hold_stdin=True` itself keeps working and can drop both.
2. A script that starts `renode` itself gets nothing from the kit: move it to `labkit.resc run`.
3. Run the reference once on the old and once on the new image with the same seed. The node logs, plant
   files and dumps must be byte-identical and `checks` in `results.json` equal; then use `--cpu 1`.

1.6.0 also carries the matrix rows `class=host-only`, `class=red-team` and `name: pass`
([declaring rows](#mutant-matrices-labkitmatrix)); a matrix that uses none of them reads as before.
Trusted firmware can be built once, in the image, with `labkit.prebuilt` (below).

**New in 1.6.1.** The end of a run is proved by a file the script writes through the monitor, no longer by
the console alone: `echo` prints one character at a time, and a log line that landed inside the marker made
a finished run void. `run_renode` reports `end_seen_in` (`file`, `console`) and `virtual_seconds`. A script
that ends with `Resc.finish()` needs no change. One that writes `echo "LABKIT-END ..."` itself (HALO, VanGate,
GhostTag) still has only the console: put `labkit.resc.end_marker(seconds)`, two lines, in its place.

1.6.1 also stops a run that writes more than `output_limit_mib` (64) to Renode's log and the files Renode keeps
open: firmware that writes to a register the chip does not have gets a warning line per access, which filled
containers until they were killed. `completion.judge` counts it as the firmware's doing, so `run-completes`
fails and the run is not void. What a scenario does: [RUNTIME.md](RUNTIME.md), section 6.

**New in 1.7.0.** A script can note how far the run had come: pace marks (above, under the table of
endings). A scenario whose trusted logs carry no time of their own was always blamed for a processor
budget stop; with marks the kit knows whether the run was at half of its plan. Nothing changes for a
script without marks. What a scenario does, and what was measured: [RUNTIME.md](RUNTIME.md), section 10.

**New in 1.7.1.** The participant's user has a number of its own in every container. The kernel counts
`Limits.processes` per user over the whole node; with one number for all, the runs of a loaded node shared 512
processes, and a correct run could not start its next command (void, twice in our flights). `Sandbox(uid=...)`
still overrides it. The name `PARTICIPANT_UID` is gone: a harness that imports it (only AquaLine did) leaves
`uid` out, and a test that expects 61234 reads the number from the run.

**New in 1.17.0.** A loop or a chain of resets that begins in the third slice is the firmware's. Until now the slice before it was compared
with Renode's own start, the dearest of most runs: GhostTag's resets from second 2 on (10.8, 2.2, 12.7, 18.4, 23.1 s a slice) used up the budget and were
void each time, "run it again". One slice after the first is enough now. Read over the 896 judged runs of the five matrices that
record slices (CarpatSat, MeterLink, TurnKeeper, MedPanel, RailLock): in no accepted run do all later slices cost more than 1.13 times the
second one, and five times is asked for; no stopped run of those matrices changes its verdict. A loop from the second slice on still has only
Renode's start to be compared with; the distance reached (under a quarter of the plan) tells most of those.

**New in 1.16.1.** `any=` in EXPECTED (below). Only the matrix tool changed: no base image, 1.16.0 stays the one to build on.

**New in 1.16.0.** A failed build names its errors. Each scenario showed the first line with `error:` on the console, and 34 of the
52 failed builds with a log in our sessions had more than one (a forgotten `#include` gives up to nine, and it shows in the list, not in the first
line). `labkit.results.build_errors(build.text) or build.why()` gives up to five, each once, without the sandbox's directory. Three lines no longer
pass for the reason: west's "FATAL ERROR: command exited", gcc's "collect2: error: ld returned", and nothing at all where no compiler failed
(PartiSafe: "Too many thread objects (37); Increase CONFIG_MAX_THREAD_BYTES to 5" was reported as "exit code 1"). `Results.build` and
`hostjudge.not_built` use the same rules. A budget stop without any look at the shares now names both causes: firmware that never sleeps, and
firmware that reads the clock or a device register again and again between its sleeps.

**New in 1.15.0.** The slice a loop began in can hide it. VoltChain's resets, 200 ms apart from 27.3 s of 41 on, took the slices
from 24 to 90 to 213 processor seconds: the last ones are nine times as dear as before, but not five times the 90, and a reset
clears the count of executed instructions, so the shares stayed at 2 %. The run was void each time. `completion.turned_dear` now
leaves that one slice out of both sides. Read again with it: none of 351 complete flights of AquaLine and 178 of TurnKeeper turns
dear at any point it could have been stopped at; of eleven of VoltChain only the row that resets for ever does.

**New in 1.14.0.** A check can have nothing to judge: RailLock's rule "a route is given back behind its train" holds in a
run without a train, and the starter of its level 2 had 20 of 30 points that way. `results.not_shown(id, title, detail)`
records such a check beside the one that failed: neither passed nor failed, its points stay in the total, the run is not
void, and one fault does not look like five. A run in which nothing failed has no excuse for the missing situation:
record the check as failed there, `write()` refuses anything else. Also new in `completion.judge`: where the script ends
with the work and not at a fixed time, a firmware that got stuck lets the run go on until the budget is gone. SlideStage's
stood at 19.2 s of 8.8 and was void each time it was flown. Virtual time past the plan is nothing a loaded machine makes, so from `OVERDUE` = 1.5
times the plan on the run fails `run-completes`. A `busy_limit` of 1 or more now counts as no limit in that judgement.

**New in 1.13.0.** A firmware can sleep nine tenths of the time and still use up the budget: GridSync's red team
program `loop_counter` reads a device register in a loop for 30 ms at a time with interrupts locked. Its busy
share is 11 %, a virtual second costs 15 processor seconds on three boards (the reference: one), and the run stood at 8 of 40 s when
the budget of 130 s ended it. 1.9.0 to 1.12.0 called that the grading machine's fault each time. The budget is three times the
dearest accepted run, so a run that has not come a quarter of its way (`FAR_BEHIND`) is at least twelve times as
dear as that one, or six times where the budget is only 1.5 times (UndaVerde). Of 832 flights of a reference, 96 groups with the same image and
seed, the dearest was 1.55 times the cheapest (a loaded node: 1.8). So `completion.judge` fails `run-completes` there
and says what to look for. From a quarter of the plan on such a run is void as before.

**New in 1.12.0.** An awake slice is not always five times as dear as a sleeping one: in UndaVerde it is two
and a half times, and a loop from 40 of 60 s on was void each time. `run_renode` now keeps every machine's share
in every slice (`slice_busy`), and `completion.judge` blames the firmware when a participant machine is above
`awake` in every finished slice from some slice on, and these with the open stretch cost at least half the
budget. `awake=` of `judge` replaces the constant 0.5 where an accepted design is busier than that (TimeCage: 54 %);
[`slice_steps.py`](../bin/slice_steps.py) prints the largest share a slice of an accepted run had. The results keep
`renode_slice_busy`.

**New in 1.11.0.** The rule of 1.10.0 for a loop that begins late compared only the stretch after the
last mark, so a loop whose cost was split over two slices or more stayed void each time it was run.
TurnKeeper's resets from 5.3 s of 8 on cost 16 s in the slice they began in and 26 s in the open one, of a
budget of 50 (`bn11rev-l1`, both seeds void). `completion.turned_dear` looks for the slice from which on
every slice cost more than `LATE_FACTOR` times the dearest before it, all of them together at least half the
budget. The first slice carries Renode's start and is left out of the comparison when two others stand before
that point. Also new: `Completion.stop` keeps `renode_slice_cpu` and `renode_open_cpu` in the run information of
the results (a grader that words its endings itself adds them from `slice_cpu` and `open_cpu`), so that a scenario can see whether an accepted design has such a step of its own (none may come near
it: [`slice_steps.py`](../bin/slice_steps.py)). The text about the share no longer names the budget's factor,
which is the scenario's.

**A reset in the twin.** Renode keeps flash and RAM over `machine Reset` and over a reset the firmware asks for,
but forgets where the vector table is: without a reset macro the processor stands still at address 0, and the
run goes on with a dead node. Three macros, for three things: `sysbus.cpu VectorTableOffset 0x08000000;
sysbus.nvic Frequency 168000000` restarts from flash with the RAM as it was, as the board does (20 ms of
processor time a reset); `sysbus LoadELF` also clears what the ELF covers, `__noinit` words too;
`Resc.power_cut` destroys the RAM. `ExecutedInstructions` starts again at zero at every reset: a check on that
count needs a bench that adds up (TurnKeeper's `BusPeer.Load`), or a loop hides behind a reset.

**New in 1.10.0.** A firmware that runs normally for a while and then resets itself without end
(a reset costs Renode much and executes few instructions, so the processor budget ends the run
early while the busy shares look low) is told so instead of "run it again". With `slice_cpu`,
`last_mark_s` and `open_cpu`, `completion.judge` fails `run-completes` when a finished slice exists,
the dearest finished slice costs more than 0 (`max(slice_cpu) > 0`), the open stretch costs more
than `LATE_FACTOR = 5.0` times the dearest finished slice and at least half of the processor budget:
a loaded node adds at most about twice to every slice (measured 1.8 in BUDGET-AUDIT.md), while a
late reset loop costs tens of times more. The first slice carries the boot and is the dearest of a
normal run, which only makes the rule more careful (the first slice is one of the finished slices
compared); a scenario whose last slice is genuinely dearer than the others is caught only at 5 times
the dearest finished slice and half the budget. A record without the keys is judged as in 1.9.0.
Measured on PinVault level 1 (kt20-new2, seeds 1 and 2): the reference's slices were dearest 8.53 s
and 8.20 s (the first slice, with the boot), median 4.615 s and 4.565 s, and its open tail 4.234 s
and 4.294 s, 0.50 and 0.52 of the dearest finished slice; the late reset loop (kt20-fix, the same
two seeds) had open 151.448 s and 163.395 s against dearest finished slices 14.41 s and 6.90 s. A
participant machine whose `busy` share at the last mark is above `AWAKE = 0.5` used its budget
itself: `completion.judge` now fails `run-completes` for it with its share in the text ("its
processor was busy 99.9 % of the time") before the shares rule and the half-plan rule, because the
budget is three times the dearest accepted design and a loaded node makes a run at most twice as
dear. Shares at or under 0.5, no share, or only trusted machines above it keep the old rules, and
the shares rule's text now adds "If this happens every time, your firmware keeps the processor busy
somewhere." (TideMark's `uart_flood` rule, `awake` in `grade.py`, now lives in the kit.) In the
report, a failed build shows `build.first_error` first under "The first error" as preformatted text
before the other error lines and the log; `Results.build(ok=False, log_path=...)` fills it from the
first `error:` line with its source, caret and `note:` lines (at most 12, clipped to 400 characters,
ending before the next `error:`/`warning:` or a line starting with `[`, `ninja:`, `FAILED:` or
`cmake`), or, if no line has `error:`, up to six lines around the first `undefined reference`. It is
`[]` when the build passed or nothing was found, and the persona run view prints it after the
summary of a red build.

**New in 1.9.0.** A firmware that never sleeps is told by its instruction count, not by how busy the
cluster was. `pace_mark(token, busy=("c0",))`, `paced_run(..., busy=())` and `Resc.run_for(..., busy=())`
append ` busy=<machine>:<instructions>/<mips>` to the mark; `run_renode(..., busy_limit=0.6, busy_after_s=1.0)`
stops at the first mark at or after `busy_after_s` whose busy share is above the limit with exit code 155
and `busy_exceeded: {machine, share, at}`, and reports `busy` and `busy_last` when the marks carry them.
`completion.judge` fails `run-completes` with the sentence "the simulation was stopped at 6.0 s of 60: until
then this firmware kept the processor of c0 busy 100 % of the time, the limit is 60 % ..."; `participants=`
names the firmware's machines as for a CPU abort (without it, the one machine that is counted is the
firmware's; two and nobody named is void). A machine that was reset keeps what it executed before. Cut the run so that
one slice of a firmware that never sleeps costs far less than the processor budget: the budget cannot blame what
no mark has seen yet. When the processor budget ended a run whose `busy` and
`busy_last` shares are all at or under the limit, the run is void (since 1.13.0 only from a quarter of the plan on);
otherwise the half-plan rule applies. The command line takes `--busy-limit` and `--busy-after`.

**New in 1.8.0.** Firmware that jumps to an address with neither RAM nor flash (a function pointer never set, a return
address overwritten by a stack overflow) makes Renode log `CPU abort` and hang; every grader waited for the wall limit and
called the run void. `run_renode` reads what is new in the log every 0.1 s, gives Renode 2 s after such a line and stops it
with exit code 154. `cpu_abort` in its result is `None` or `{machine, pc, line}`; `machine` is what stands before `/cpu`,
empty when one machine flies. `completion.judge(..., participants=REGEX)` names the machines that run the participant's
firmware (`fullmatch`): **a harness with more than one machine has to pass it**, or an abort stays void there. Results
without `cpu_abort` are judged as before. Measured on CargoLog: 7.6 s and a failed `run-completes` instead of 900 s and void.

**New in 1.7.2.** `Verdict.check` shows the first five wrong cases of a host suite; when there are more, it ends with
"and 12 more, in all: modes 17 of 17", counted by the first word of a case's id, so that a participant sees
which file to open (asked for in three CarpatSat sessions of 31 December). Name a suite's cases after the
function or file they reach. `ram_fill` covers the 256 KiB of SRAM that Renode's F4 has, not the 128 of the F407:
state kept above 0x20020000 would have outlived a power cut.

**A failing line a student can act on.** `error_messages` is among the lowest ratings in the
persona sessions and an unclear message the largest cause of lost time after real difficulty
([tables](../results/feedback/FEEDBACK-TABLES.md)). Give a failing check the first pair that
disagrees, when it happened, and the statement section that defines its terms, and name the
faults once with `window`:

```python
results.window("F1 corrupt reply", 5.0, 5.5, checks=["bus-retry"])
results.check("bus-retry", "Retries a corrupt reply", ok, detail="no retry after F1",
              expected="50 to 200 ms", actual="812 ms", at=[5.128], see="Bus faults")
```

The report puts the first failing required check on top ("Start here"), says which window the
failure fell in or followed, draws all windows on one axis and tags the timeline rows inside
them. Fill these only with what the participant may know. Marks on a plotted line go in the
`bands` of `series`: `{from, to, label}` shades a range of values, `{x0, x1, name}` a stretch
of the x axis, `{y, name}` draws a limit. (Before 1.3.0 the last two were silently not drawn.)

**Since the earlier run.** `results.write(out, previous=PATH)`, or `LAB_PREVIOUS_RESULTS=PATH`
in the environment, compares with the results.json of the participant's earlier run: fixed,
broken, still failing with the same or another message, numbers that moved, and whether the
seed changed. It never changes the verdict; an unreadable file or another level gives a reason.
Outside a run: `python3 -m labkit.compare OLD.json NEW.json`, or
`python3 -m labkit.report OUTPUT_DIR --previous OLD.json`.

**Starter baseline.** Measure which checks the untouched starter passes (the scenario's
goal check runs the starter anyway), write the ids into `scenario.yaml` as `baseline:`, and
have the validator call `results.baseline(ids)`. The report then shows "Your task: K of M
checks beyond the starter" under the score, tags the starter's checks, and names any of them
that the participant broke. Why: on 2026-12-23 the untouched starter scored 90 % on YubiKey,
73 % on AquaLine and 65 % on HALO level 1.

`write()` prints `LAB_RESULT scenario=... passed=0|1 ... verdict=pass|fail|void` (with
`task=K/M` when a baseline is set) and returns the exit code: **0 pass, 1 fail, 3 void**, so
the entrypoint can exit with it. Rebuild a report alone with
`python3 -m labkit.report OUTPUT_DIR`.

## Mutant matrices: `labkit.matrix`

`prepare` turns a reference tree and a directory of patches into a pack for `lab batch`;
`compare` reads the batch output (or directories of single `lab run`s, with `--label REGEX`)
against EXPECTED. Run both with `--help` for the options.

A pack that ran in several batches is compared in one call, `compare --expected E OUT1 OUT2`: a row label
that names its setting (`mutant@setting`) means the same row in every directory, so a row is missing only
when no directory has it. Only labels without a setting (single `lab run`s) take the directory's name as one.
A `--parallel` batch is one directory, also when it was stopped before its tables were merged.

**EXPECTED**, one format for all scenarios:

```
host-suite: native-tests
crc_ignored: always=bad-record sometimes=-
late_retry: always=busy-retry sometimes=poll-period note=depends on the phase
[level 1]
uds_open: always=- sometimes=- class=not-applicable note=level 1 has no UDS task
[level 2]
uds_open: always=uds-security sometimes=-
frozen_reply: always=register-map sometimes=- class=red-team
darius: pass note=the solution of session 14
```

- `always=` lists the checks that fail at every setting (seed, phase), `sometimes=` those that
  may fail at some; `-` means none. Any other failed check is a mismatch.
- `any=a,b` (after `sometimes=`, which names them too) says that at every setting at least one of these fails, and the
  draw decides which. Without it a mutant with `always=-` counts as caught on some settings only, and gate item (c) fails.
  Measure it at a few hundred seeds of the twin. (YubiKey's `ring_7` takes a drawn repeat back into its ring of seven and
  then refuses the printed one: 306 of 401 draws fail `drawn_replays`, the other 95 `ring_holds_eight`.)
- `class=` is `equivalent`, `not-required` or `not-applicable`, for a mutant nothing is meant
  to kill, or `host-only`, for one the graded host suite kills at every setting and that promises
  no run check: `always=` holds only ids of the `host-suite:` line (and `build`), run checks it
  fails on some or all flown settings are listed in `sometimes=`, and `note=` says why no run shows
  it; it excuses no survivor. `note=` takes the rest of the line and comes last. `#` starts a comment.
- `class=red-team` is for firmware that attacks the grader: `always=` and `sometimes=` say which checks stop it,
  and one run that passes is a mismatch. `name: pass` is somebody's own solution, which must pass every run.
  Both may be tried at settings of their own and are not in `mutants=`.
- `host-suite:` names the checks that come from tests compiled for the host.
- Lines before the first `[level N]` apply to every level; with sections, pass `--level N`.
- A `SUPERSEDED` file beside EXPECTED names old rows of repaired patches that are not judged:
  tab-separated `label<TAB>batch<TAB>reason`, `#` comments allowed. `batch` is the run id in the
  batch's `metrics.json` (`run_id`; older records `id`); for a `--parallel` batch write the pod's
  run id (its `metrics.json`), and the directory-name forms (`<batch>`, `<batch>/<pod>`,
  `<batch>-<pod>`) are accepted too. `compare` reads `--superseded FILE`, or `SUPERSEDED` beside
  `--expected` when the option is absent, prints `superseded: N rows (label at batch, ...)`, and
  the gate reads the file beside each EXPECTED it reads and reports `N rows superseded`. A line
  naming no row on disk is a problem (`SUPERSEDED names no row: label at batch`); a superseded
  row with no other judged row at its setting is a mismatch (`superseded and not flown again at
  sN`); a reference, starter or pair (`-again`) row cannot be superseded (error).

| Class | Meaning |
| --- | --- |
| `killed-by-run-check` | At every setting a required check outside the host suite fails. |
| `host-suite-only` | Fails at every setting, but at some only through the host suite or a stopped build. |
| `survives` | Passes at one setting or more, and has no `class=`. A grader defect until explained. |
| `harness` | The row is `always=build sometimes=-` and only the build failed: firmware that must not build. It tests the harness, is no mutant and is not in `mutants=`. |
| `red-team`, `solution` | Stopped at every setting; passed at every setting. No mutants. |
| `equivalent`, `not-required`, `not-applicable`, `host-only` | As declared, and the runs do not contradict it. |
| `mismatch` | Differs from EXPECTED, did not build, was not run at some setting, or a run gave no verdict. |

The exit code is 0 only without `mismatch`, `survives` and `PROBLEM` lines (a failing
`reference` row, a run EXPECTED does not name, an unknown check id); 2 is a usage mistake. Give
the matrix a `starter` row: `compare` then warns when a mutant returns the starter's results to
the letter. Nine GhostTag attacks were counted as killed on 24 December while the image had run
its own starter (`tests/fixtures/gt20rv`).

## Tests

```bash
./.lab run --image renode-lab/pytest:py3.12 --firmware factory/kit \
  --firmware-path /work --cpu 2 --mem 2Gi --id labkit-tests \
  --cmd 'cd /work && python3 -m pytest -q -p no:cacheprovider tests'
```
