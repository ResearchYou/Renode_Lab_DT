# SlideStage: the trusted side (ss03, build step 2 first half)

One STM32F4 (`stm32f4_disco`, Zephyr 4.4.1). Model [`StagePlant.cs`](../trusted/renode/StagePlant.cs):
class `StagePlant` at `sysbus 0x50000000`, request interrupt NVIC line 62, pins in/out. Script:
[`gen_resc.py`](../trusted/tools/gen_resc.py). Plan: [`gen_plan.py`](../trusted/tools/gen_plan.py)
writes the plan text from `stage.draw`; the model draws nothing the plan holds. Judge:
[`judge.py`](../trusted/tools/judge.py) runs `stage.evaluate` on a log and prints beside it what
`stage.fly` gives for the same row. [`trusted/model/stage.py`](../trusted/model/stage.py) is the
source of the rules; the prototype in the hub's `factory/plans/slidestage` is older (no `idle`).

| File | What it is |
|---|---|
| [StagePlant.cs](../trusted/renode/StagePlant.cs) | the stage (true position, rotor, switches with bounce, mark, slip), the bench (plan, registers, request loop, STOP, timeouts, log, STAMP) |
| [ss_bench.c](../firmware/src/ss_bench.c), [main.c](../firmware/src/main.c) | harness registers, NVIC 62 request interrupt, STOP latch, pins, clock, request loop |
| [ss.h](../firmware/include/ss.h) | given interface; the student's files are `src/ss_pure.c`, `src/ss_pure.h`, `src/slidestage.c` (stubs build and do nothing) |
| [gen_plan.py](../trusted/tools/gen_plan.py), [gen_resc.py](../trusted/tools/gen_resc.py), [judge.py](../trusted/tools/judge.py) | plan text/parser, Renode script, verdict |
| [stage.py](../trusted/model/stage.py) | the rules: plan, reference flight, every mutant of the model and `evaluate` |
| [stage.sh](../trusted/tools/stage.sh), [run_cluster.sh](../trusted/tools/run_cluster.sh) | what a pod gets, and the flights |
| [smoke/smoke/ss_pure.c](../trusted/smoke/smoke/ss_pure.c), [slidestage.c](../trusted/smoke/smoke/slidestage.c) | the reference policy of `stage.py` both levels, with the D7 switches as `-D` names |
| [smoke/latency/](../trusted/smoke/latency/) | step 2 measuring firmware (`main.c`), `EdgeLog.cs` and `run_latency.sh` |
| [native/driver.c](../trusted/native/driver.c), [native/suite.py](../trusted/native/suite.py) | host suite: the driver returns raw values only; the cases and expectations (stage.py for the integer functions, exact Decimal for the interval within 10 us, D3) live in suite.py; cases are drawn with `random.SystemRandom` |
| [tools/checks.py](../trusted/tools/checks.py) | the check table of SPEC section 5 (weights 25 and 37) and a thin wrapper turning `judge.judge` into rows |
| [tools/grade.py](../trusted/tools/grade.py) | one graded run: given/ plus the three participant files, build and host suite in a Sandbox, manifest, plan, Renode, `labkit.completion`, `checks`, `results.json` |
| [Dockerfile](../docker/Dockerfile), [Dockerfile.ide](../docker/Dockerfile.ide), [entrypoint.sh](../docker/scripts/entrypoint.sh), [scenario.yaml](../scenario.yaml) | one image per level (`ARG LEVEL`), the IDE of the level, the manifest; [renode/README.md](../renode/README.md) is the participant's guide to the report and `stage.log` |
| [typed_lines.py](../trusted/tools/typed_lines.py), [flown_margins.py](../trusted/tools/flown_margins.py) | typed lines of a reference against its starter; margins of flown runs from `stage.evaluate` |
| [reference/](../reference/), [levels/](../levels/) | references and starters, see [REFERENCE.md](REFERENCE.md) |
| [firmware/tests/run.sh](../firmware/tests/run.sh), [test_pure.c](../firmware/tests/test_pure.c) | the participant's sample suite: 24 known answers from SPEC section 7 and the calibration example, no solution in it |
| [tests/data/pure/](../tests/data/pure/) | five accepted `right_*.c` designs, the 14 single-change `wrong_*.c` designs and the stub they are tested against on 20 suite draws each |
| [tests/](../tests/) | plan against `stage.draw`, calibration, flown logs, rotor replay, D4 banks |

ss10: `idle` (R16) makes the processor's idleness a requirement at both levels. `StagePlant.cs`
writes the two LOAD lines (right after the first `REQ`, right before `END`); the model writes them
too, with `SLEEPING_SHARE = 0.02` or `NEVER_SLEEPING_SHARE = 1.0`; `evaluate` checks
`IDLE_LIMIT = 0.50`; `checks.py` gives it 2 points after `deadline` (level 1) and after `slip`
(level 2), 25 and 37 points. `grade.py` cuts the script into 205 slices of 0.2 s with kit 1.10.0
pace marks carrying the busy share of `stage` (`busy_limit=2.0`: no run is stopped early, so a
firmware that never sleeps gets its whole report). Whose a budget stop is decides
`labkit.completion`; when the processor was busy more than half the time, `idle` fails beside
`run-completes`. `idler`, `polls_clock` and `poll_yield` now fail `idle` only; `polls_switch`
(level 2) waits awake in the homing only, 22 % of the run, and passes. A `sleeps_then_polls`
candidate was measured and left out (numbers in MEASUREMENTS.md). The home failure text names the
rule (`switch sequence`, `approach speed`, `back-off count`, `debounce`, `final position`) and the
time of the log line before the list of switch edges. Details:
[SPEC-DELTA-ss10.md](SPEC-DELTA-ss10.md); shares and flights: [MEASUREMENTS.md](MEASUREMENTS.md).

ss08: the rows of SPEC section 6 are the patches in `trusted/mutations/l1` and `l2` (the
wrong designs, the red team, the accepted alternatives, the never-sleeping rows and
`jump_to_nowhere`), with their expected failures in
[mutations/EXPECTED](../trusted/mutations/EXPECTED),
generated by [expected_rows.py](../trusted/tools/expected_rows.py). `tests/pack.py` writes the
`lab batch` pack of a level and `tests/test_mutants.py` checks the patches, names, pack and host
suite. [INSTRUCTOR.md](INSTRUCTOR.md) names the scenario checks, the rows with their failed checks
and seconds, how to run a row and the budgets.

ss04: `grade.py` is the one grading program (see `docs/SPEC-DELTA-ss04.md`): only `src/ss_pure.c`, `src/ss_pure.h` and `src/slidestage.c` are taken; `stage.sh` stages `trusted/given`; the build passes no `-D` (its cmake cache is named by `XDG_CACHE_HOME`); measured rows in `docs/ss04.md`; `gen_resc.script()` is unchanged and the grader adds its own include path and `end_marker` before `quit`; `planned_s` falls back to 2.4 s (level 1) / 8.8 s (level 2) from the `ss02y` seed-1 references when `stage.log` has no END. Environment names are `SS_*`.

ss06: `stage.evaluate` counts the situations each run check judged; a check that found none of
its positive condition fails with a plain sentence (a check that found nothing does not pass).
Processor budget and wall limit are 410 and 930 s at level 1, 430 and 1080 s at level 2
([MEASUREMENTS.md](MEASUREMENTS.md)); since ss10 the script has pace marks with busy shares and
a budget stop reports the last `STAMP` of `stage.log` (`stamp=` of the TrustedLog). The image is one `docker/Dockerfile` with
`ARG LEVEL`: only the chosen level's starter and statement are placed in `/workspace`, the
participant's files are `src/ss_pure.c`, `src/ss_pure.h` and `src/slidestage.c`, the harness is
root's, and `harness/given/` is `firmware/` without those three files and `tests/`. The IDE
picks the same level in its `pick` stage (`docker/Dockerfile.ide`, `docker-compose.yml`).

ss03: D1 trimmed the student interface (`ss_deadline_us`, `ss_stop`, `ss_answer` are gone from
`ss.h`, the stubs and the smoke; the smoke keeps a `static ss_stop` and calls `ss_bench_answer`)
and D2 made `ss_move_shape` return `void` since nothing reads its result. The host suite judges
the five pure functions only on the corners of SPEC section 7; `ss_interval_us` is judged
within 10 us of the exact real value with `Decimal` (D3), never against `stage.py`'s scaled
roots. `trusted/tools/checks.py` carries the table and wrapper; `trusted/native/` is staged by
`stage.sh`. Details and the measured choices are in `docs/SPEC-DELTA-ss03.md`.

## The stage model

`StagePlant` implements `stage.Stage` line by line: `_check_step`'s start, speed and 20 ms
windowed acceleration rules with the tolerances 115 / 2090 / 23 000, whole numbers and the same
double operations in the same order; `set_enable`'s abrupt-stop `LOST ... back=1`; `step_pulse`
(true position, switches, log; a pulse the rotor cannot follow logs `LOST` alone, as
`stage.py` does, not `STEP`); the home switches drawn at `home_x`/`home_y`, the reference mark
at `home_x + 578`, the slip and the drawn bounce (at most 2 ms, an even number of extra edges
ending in the closed state). The rotor is driven by the rising STEP edge of PD0 (x) and
PD3 (y); DIR PD1/PD4 and ENABLE PD2/PD5 are logged on their edges. The model drives home x PC6,
home y PC7 and mark x PC8. Every GPIO edge and every register event calls the CPU's `SyncTime`
before taking the time, as `timecage-probe/PinLog.cs` does, so an edge carries its executed
microsecond.

Level 1 never drives the switches (`SWITCH` lines are level 2 only). The log is exactly the
table of SPEC section 2 (`MODEL`, `REQ`, `ANS`, `EN`, `DIR`, `STEP`, `LOST`, `SWITCH`, `SLIP`,
`STOP`, `STAMP`, `END`, plus `GIVEUP` after three unanswered requests); only the model writes
it. `STAMP` is written on the model's own 100 ms timer and in order before a line at or after
the stamp time; `END` follows the last stamp, then the model prints `STAGE_PLANT_END` and halts
the CPU. A run without `STAGE_PLANT_END` in `renode.log` is void (Renode exits 0 after a C#
compile error).

The bench offers the first request 200 ms after start, so Zephyr's boot and `ss_start()` finish
before a request's deadline starts; after that it offers the next request 1 ms after an answer
(`GAP_US`). An unanswered request is dropped after 12 s, three in a row write `GIVEUP`. A
`STOP` is asserted when the observed x-step intervals show the requested phase or at the 2.5 s
fallback; STOP is a register the firmware polls in its timer interrupt (`ss_bench_take_stop`),
cleared with the answer. The slip is the plan's time after the request; the model logs `SLIP`
and moves the true position and the mark switch.

## Registers and interrupt (`0x50000000`, 32-bit)

`0x00 OP` (1 move, 2 home), `0x04 X_UM`, `0x08 Y_UM`, `0x1C REQ_ID` are written by the model
when a request is offered and raise IRQ 62; the firmware reads them and writes `0` to `0x1C` to
acknowledge. `0x0C STOP` is 1 while a stop is asked; `0x10 ANS_ST`, `0x14 ANS_X`, `0x18 ANS_Y`
are written by the firmware; writing the request number to `0x1C` commits the answer, which the
model logs (`done` 0, `refused` 1, `fault` 2) and clears STOP.

## Timer choice (D5)

The smoke firmware uses **TIM2's registers with `IRQ_CONNECT`**, not Zephyr's `counter` driver:
the student must write reload values in the handler and read the update flag, and this needs
six register stores and one NVIC line, while the counter driver hides the ARR write and costs an
API layer. Renode's STM32F4 timer raises the update flag only with `DIER.UIE` set (confirmed).
Renode's platform file runs every timer at 10 MHz; `gen_resc.py` sets the board's clocks, 84 MHz for TIM2, so prescaler
83 gives a 1 us tick (839 a 10 us tick). Renode's update period is the value written to ARR (the chip's is one tick
longer). A new ARR written in the handler holds for the very next interval: the 100 -> 1900 -> 100 steps/s ramp's 380
logged intervals follow the requested values (`ss02-pod9`, error -1/0/+1 us).

An interrupt that falls together with the system tick is served at the end of the running quantum. The quantum is
therefore 20 us and not the lab's usual 100 us: the latest pulse of 38 000 was 16 us late instead of 90
(`ss02x-q`; docs/SPEC-DELTA-ss02.md, row 5). The smoke's one-shot handler keeps the planned phase while the
interrupt is at most 40 us late and starts it anew after a longer stall; at 20 us a periodic timer passes too.

## Smoke firmware and switches (D7)

`trusted/smoke/smoke` follows `stage.py`'s reference policy at both levels; `-DSS_LEVEL=1|2`
picks the level. Switches, one per row, named as SPEC section 6: level 1 `no_ramp`,
`accel_30_too_steep`, `no_pause_on_reversal`, `creeps_at_start_stop`, `ramp_table` (accepted);
level 2 `homes_on_first_bounce`, `axes_one_after_another`, `gentle_stop`, `ignores_slip`,
`ramp_table` (accepted). `silent` is the untouched stub firmware (`variant stub`). All pulses
come from the TIM2 update interrupt; a step is a low-then-high write of the axis STEP pin in
the handler, the next reload value is written there too. The fast homing profile is
`move_shape(1200, 100, 400, 20000)`; after the switch closes the handler builds the decel
intervals from the current speed, the main thread does the 5 ms open debounce, the 20-step
back-off and the 100 steps/s slow approach with 500 us polling. The smoke is not the level 1/2
reference of build step 3.

## Run

```sh
trusted/tools/stage.sh DIR
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.8.0 --firmware DIR \
  --firmware-path /work --id ss02-... --collect /workspace/output --cpu 1 --mem 1800Mi \
  --cmd 'bash /work/trusted/tools/run_cluster.sh l1s1_ref:1:1:240:smoke: l1s1_silent:1:1:300:stub:'
python3 -B trusted/tools/judge.py OUT/l1s1_ref/stage.log --plan OUT/l1s1_ref/plan.txt --row reference
```

The references and starters (image `...-kit1.9.0`) are the variants `ref1`, `ref2`, `start1`,
`start2` of `run_cluster.sh`, built without `-D`, with `-Wextra`; rows end in an empty `defs`:
`s1:1:1:300:ref1:`. `stage.sh DIR --level 1 --seeds 1-40` writes one level's plans.
`python3 -B trusted/tools/flown_margins.py LEVEL OUTDIR` reads the flown runs.

`gen_resc.py` unregisters `sysbus.fsmcBank1`, `sysbus.rom1` and `sysbus.rom2` right after the
platform loads (D4), sets NVIC 168 MHz, the timer clocks, the 20 us quantum, advance-immediately and serial
execution, and `RunFor 00:00:41.000000`. `run_cluster.sh` gives every Renode run a wall
timeout by pid and measures wall/user/sys/maxrss.

## Measurements

Every row of the smoke at seeds 1 to 3 of both levels, 44 runs, quantum 20 us, timers at the board's clocks (`ss02y-l1`, `ss02y-l2`):
the failed checks on the twin are the host model's in all runs but `gentle_stop`'s three. There the twin adds `reported` and
`no-loss`, and the smoke is at fault: it takes the speed at STOP from a whole-number root, its first interval after the stop is 667 us where
the ramp has 529, and that step is braked harder than the rotor follows. A reference must not round a speed to whole steps per second.
Two runs of seed 1 are equal byte for byte at each level.

| Reference, three seeds | Level 1 | Level 2 |
|---|---|---|
| request to the first edge: least, middle, most | 12, 12, 22 529 us | 13, 74, 32 903 us |
| refused answer after its request | 4 us | 5 to 6 us |
| answer after the last step | 0 to 1 us | 1 us; 9 ms after the last home (debounce) |
| answer to the next request | 1000 us | 1000 us |
| pulses, virtual time | 2894 to 3203, 2.4 to 2.6 s | 6656 to 6764, 8.8 to 9.0 s |
| Renode: wall, processor, peak memory | 23 to 28 s, 23 to 28 s, 0.80 GB | 37 to 51 s, 37 to 51 s, 0.93 GB |
| the silent firmware, 36.3 virtual s | 63 to 77 s, 77 s, 1.05 GB | 59 to 79 s, 79 s, 1.12 GB |

The longest pick-up holds the intervals of a long move, computed one by one with a 64-bit root before the first step, and the pause of a
reversal where there is one.
