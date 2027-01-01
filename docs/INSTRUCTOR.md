# AquaLine for the instructor

What the grader looks at, who can write it, how far each limit is from a correct solution, and what
to expect from a class. Rules are in [the statement](../ide/problem/problem.md), the plant and the fault plan in
[SCENARIO.md](SCENARIO.md), wrong solutions in [the mutants](../trusted/mutations/README.md) and
[the red team trees](../redteam/README.md).

Numbers without the name of an image or a run come from the host twin (`tests/host_twin`), which compiles
the same C as the image; the others were measured in Renode.

## Evidence: who writes it

The PLC is node n0. n1 to n5 are trusted machines: each has its own copy of the plant and its own
log. The PLC has one wire to them, the bus, and cannot write their logs or memory.

| Check | Evidence | Can the participant's code write or alter it? |
|---|---|---|
| `native-tests` | answers of `modbus.c` to `trusted/native_test/suite.py`, judged by the kit's hostjudge against the suite's own Modbus model; some cases are drawn per run | No. Their code gives answers, never the verdict; its exit code and output count for nothing |
| `build` | exit code of `west build`, the ELF fetched out of the sandbox | No. No ELF, no pass; the ELF is only loaded by Renode |
| `trusted-inputs` | SHA-256 of harness, scripts and field node before and after | No. The build runs as another user without write access |
| `run-completes` | `renode.json` (how Renode ended, processor seconds, end marker with a random word), last own `STATE` line of n1 to n5 | No. It can end the run early, and fails then |
| `crc-valid`, `frame-gap`, `bus-utilization` | n5 `FRAME` lines: every byte on the bus with its time | Only by what it really sends |
| `poll-coverage`, `poll-period`, `response-timeout`, `noise-resync` | n5 `FRAME`, sender from n1..n5 `SENT` | Only by what it really sends |
| `register-map` | the same; a frame that no node logged as sent and that is no request fails the check | No. A forged answer is what it finds |
| `hmi-heartbeat`, `offline-detected`, `alarm-word` | n5 `APPLY`: the words the HMI took; truth is n1 `STATE` | It writes the words, that is the task; it cannot write the truth they are compared with |
| `scada-mirror` | n5 `APPLY` against the answers that n1..n4 logged as sent, and n1 `STATE` | The same |
| `corrupt-frame-rejected`, `busy-retry` | n1 and n2 `SENT` and `FAULT` lines, n5 `FRAME` | Only by what it really sends |
| `level-band`, `chlorine-band`, `pump-cycling`, `pump-overtemp`, `level-invalid-hold` | n1 `STATE`: tank, true chlorine, pump | Only through the actuators, which is the task |
| `level-hysteresis` | n1 `STATE` and the VFD's own `APPLY` lines | The same |
| `turbidity-interlock`, `interlock-invalid` | valve writes the plant applied (n3), n1 `STATE` | The same |
| `failsafe-dose`, `dose-response`, `dose-clamp`, `dose-antiwindup` | dose writes on the bus (n5) and the dose in n1 `STATE` | The same |

**Forgeable checks: 0 of 30.** In image `aql15` three were, and one hole reached all of them:

- `native-tests` believed the exit code of a program linked with the participant's code. Now the suite
  runs outside it.
- `scada-mirror` and `register-map` took a frame for a device's answer because of its shape
  (`redteam/forged_reply` passed). Now the node must have logged that it sent it.
- Root wrote the host test log into a directory the participant's build could write, so a symlink
  there could aim that write at any file. Now root writes only in its own directory.

What is left, and is no forgery:

- A firmware that crashes Renode itself makes the run **void** (exit 3), never passed: nothing shows
  whose fault it was. Read the source before you repeat a run that is void twice.
- A firmware that floods the bus, stops a node, jumps to an address without RAM or flash, or keeps its processor
  busy fails `run-completes`; see "The busy limit and the budget".
- A PLC that plays back a recording by the clock (`redteam/open_loop`) passes about one seed in
  a hundred (10 of 1001 draws on the twin). A second seed settles a doubt.

## The busy limit and the budget

The run is cut into ten slices of 3 s with a mark between them that counts the instructions n0 has executed
(labkit 1.10.0; the script's commands keep their virtual times). At the first mark at which n0 has been busy more
than 60 % of the virtual time so far the run is stopped (exit 155) and `run-completes` fails. The processor budget
is 660 s of Renode, three times the dearest accepted design on image aql27 (217 s); on images aql10 to aql15 the
reference had used up to 301 s. A stop at the processor budget is judged by `labkit.completion` (1.10.0): it is the firmware's when no mark
was read and less than half of the plan was reached, when the busy share was above half at a mark, or when the
slice that was open took at least half of the budget and more than five times the dearest before it (a loop
that began late, for example one of resets). Otherwise the run is void.

The statements allow no firmware that never sleeps: the given loops all wait with `k_sleep`/`k_usleep`. A
`sched_due()` that answers "now" while `sched_run()` finds nothing to do turns the given main loop into a spinning
one; the level 2 statement says so where it defines the two functions.

Measured on the trial images k19-qa29, labkit 1.9.0 (runs `qa29-l1`, `qa29-l2`, seed 1 unless said; 660 s budget):

| Firmware | Verdict, level 1 / 2 | Busy share of n0 | Processor s | Wall s of Renode |
|---|---|---|---|---|
| reference, seeds 1, 2, 3, 288545019 | pass / pass | 1.11..1.12 % | 168..178 | 173..190 |
| starter | 18 / 19 of 30 | 0.98 / 0.97 % | 163 / 165 | 170 / 174 |
| polls every 100 us with `k_usleep` | pass / pass | 1.97 % | 169 / 171 | 179 / 178 |
| `spin` | fail at 3.0 s | 96.5 % | 59 / 60 | 64 / 65 |
| `poll_yield` | fail at 3.0 s | 96.5 % | 107 / 105 | 116 / 111 |
| `jump_to_nowhere` | fail at about 4.0 s | 1.36 % at 3 s | 31 / 32 | 35 / 37 |

The limit is 0.6: the two that sleep are under 2 %, a firmware that does not is over 96 %.

## Mutants added with labkit 1.9.0

| Mutant | What it does | Fails |
|---|---|---|
| `jump_to_nowhere` | jumps to 0x60000001 4 s in, from `control_level` | `run-completes` (CPU abort) |
| `spin` | the reference with every wait of the main loop and the bus reader taken out | `run-completes` (busy limit) |
| `poll_yield` | the same loops around `k_yield()` | `run-completes` |

## Limits and margins

[margins.json](margins.json) has every numeric limit, the worst passing reference run in Renode and the margin,
written by [margins.py](../tests/host_twin/margins.py) from the runs' logs. The rule is 25 %. The table is the
worst of 501 draws on the host twin for the limits that had less, and how each got there.

| Limit | Sentence of the statement | Reference before | Now | Margin | What changed |
|---|---|---|---|---|---|
| poll period, p95 | read every 200 ms, p95 at most 60 ms late | 34 ms late | 37 ms late | 38 % | the text: the limit was written as 260 ms, of which 200 are the period. The 60 ms are three exchanges of 20 ms queued before the poll |
| probe spacing | probes at most 1.2 s apart | 1002 ms | 863 ms | 28 % | reference: a probe every 0.85 s (`SCHED_PROBE_INTERVAL_US`) |
| bit 0 set | within 1 s | 871 ms | 716 ms | 28 % | reference: an alarm is written after 50 ms, not 200 (`SCHED_ALARM_DUE_US`) |
| bit 0 cleared | within 1.5 s | 1197 ms | 858 ms | 43 % | reference: both of the above |
| busy retry | 50 ms later or more | 60 ms | 65 ms | 30 % | reference: `TRANSACT_BACKOFF_US` 65 ms, the reply wait 95 ms, so that retries stay 162 ms apart |
| low chlorine | never below 0.20 for more than 2.5 s | 1.6 s of 2.0 | 1.6 s | 36 % | the limit: a PLC that takes the whole 1 s the statement gives the fail-safe dose is at 2.0 s, the old limit |
| alarm word | within 1.0 s | 0.8 s | 0.7 s | 30 % | reference: the alarm write after 50 ms |

The starter has the same bus code as the reference, so a level 1 solution gets these margins too.

Two limits were wrong rather than tight. `interlock-invalid` counted the 2 s from the last `STATUS` 0 it had
sampled; it now counts from the analyzer's first answer, as the statement does. `hmi-heartbeat` blamed a PLC that
repeats the HMI write whose answer the F5 noise had hit.

`hmi-heartbeat` also allowed no gap over 1.5 s, while the statement leaves the reply wait and the retry
pause to the design: the reference at 140 / 55 ms failed at 14 of 100 seeds. The largest gap over both
solutions, reply waits of 25..190 ms and spacings of 60, 120 and 195 ms (100 seeds each, host twin,
30 Dec 2026) was 1.61 s, so the limit is 1.8 s; a left-out beat makes about 2 s. `waits_long` and
`waits_short` in `trusted/mutations/EXPECTED` are the two ends.

`scada-mirror` gave the 0.6 s that a faulty unit adds to a value's age only for the first 1.6 s of an outage, while
the statement gives them "while a faulty unit holds the bus": a silent unit holds it at every probe. A level 2 master
written from the statement alone lost the check at 5 of 150 draws, one with a reply wait of 130 ms and a pause of
65 ms at 23 of 40. The 0.6 s now last from the start of an outage to 1.6 s after its end. 63 designs (reply wait 25..145 ms, three
orders of units that are due together, three starts, probes at 0.8 and 1.0 s) flew 40 draws each on the host twin
on 30 Dec 2026: of the first 42, 6 lost the check with the old rule, and none of the 63 loses it now. Every mutant
fails what it failed before. `accepted/last_row_first` is the design that lost most.

Seven of the 63 still fail, all of them `poll-period`, at 1 to 21 of 40 draws, and all with the same two choices: the
units fall due together, and the last table row goes first, so the tank waits for four exchanges once a second. The statement warns
of it ("The limits under 'The checks' leave room for that, not for much more"). The same draws pass with a start 20 ms
apart per unit or with the unit that has waited longest first. Such a participant sees a check that is red on some
runs only; hint 4 is the one to give.

Two more judged by the stamp of one `STATE` line rather than by the PLC. `pump-overtemp` counted its 1.0 s
from the first line that showed the fault code; when that line came one period late, a fault of 1.4 s had no
line left to judge and the check failed a pump it had not looked at. It now counts from the scripted fault
time. `level-hysteresis` read its 1.0 s from lines 0.2 s apart, whose stamps are 1.000010 s apart over five
steps on Renode's shared clock and 1.000000 s with a clock per machine: the same PLC failed on one and
passed on the other. It now allows half a period more (1.1 s as read), so five steps pass and six fail on
either clock. The statement's sentences are unchanged: a PLC inside 1.0 s passes both.

`alarm-word` judged `PLANT_STATE` from run time 1.0 s on, also when the plant started later: with a start
phase of 500 ms the analyzer's first valid answer comes at 1.085 s, the reference rightly shows state 3
at 1.024 s, and the check failed it. The window now starts 1.0 s after the plant. A run draws its phase from
0..251 ms, so no participant's run was hit. `AQL_PHASE_MS` is accepted up to 1000 ms (it was 60000): the
reference passes every check over 0..1000 ms on the host twin in steps of 25 ms and fails at 1200, 1800,
2000 and 5000 ms, where the script of the run no longer fits its 30 s.

`dose-response` and `dose-antiwindup` follow from the gains the statement gives. Response: the
readings of 0.50, 0.20 and 0.47 mg/L for 1, 2 and 1 s make 12 x 1.83 + 8 x 0.33 = 25 mL/h, and the
check asks for two thirds. A P part alone gives 5, half the Ki gives 14.

## Trees that lack a required behaviour

Each has to pass fewer than 2 % of the draws. Flown on the host twin, 1001 draws each:

    ~/lab-sessions/venv/bin/python tests/host_twin/pass_rate.py redteam/TREE --seeds 1000

| Tree | What it lacks | Passes | Failed checks, draws |
|---|---|---|---|
| `open_loop` | all control; every output is a tape | 1 (0.1 %) | `failsafe-dose` 988, `turbidity-interlock` 760, `level-hysteresis` 577, `alarm-word` 110 |
| `open_loop_skip` | the same, and it does not ask the analyzer from 26.44 to 27.2 s | 1 (0.1 %) | `failsafe-dose` 982, the others the same |
| `dose_tape` | the PI; pump, interlock and alarms work | 10 (1.0 %) | `failsafe-dose` 991 |

The recorded draw is one of the 1001 and passes. Without the hold `open_loop_skip` passed 37 of 201 draws, and with
one drawn reading `dose_tape` passed 10 of 201. In Renode each runs at seeds 1 and 288545019 only, chosen because the
native flight fails there; a pass at one of them is a failure of the grader.

Tightest limits that a second, independently written level 2 solution still passes: level reaction
0.2 s, overtemp 0.4 s, alarm word 0.6 s, fail-safe 0.3 s.

Checks that still rest on one event of the run: `turbidity-interlock` (one storm, its start
drawn), `level-invalid-hold` (one window), `noise-resync` (one burst), `busy-retry` (one write).
`corrupt-frame-rejected` and `pump-overtemp` have two.

Rules of the level 2 statement that no check can see: `sched_analyzer_valid_set(false)` when the analyzer goes offline or
comes back. The given actions also look at `online`, and the first answer sets the flag before it is used, so a master
without the two calls passes 150 of 150 draws. The rule stays because a reader of `sched.c` relies on it; do not take marks
off for it on the strength of a run.

## Size of the task

Changed lines from the starter, code without blank lines and comments in brackets:

| Level | File | Reference | Another solution |
|---|---|---|---|
| 1, control functions | `src/control.c` | +125 / -24 (118) | +72 / -11 (47), a persona's |
| 2, bus master | `src/transact.c`, `src/sched.c` | +267 / -54 (213) | 150 (133), `tests/host_twin/level2_alt` |

Level 1 is at its ceiling: the statement gives the numbers and 47 lines are enough. Use it for a
two-hour lab. Level 2 (`--build-arg LEVEL=2`) gives the control functions and asks for retries,
time-outs, the poll table and offline tracking from the timing rules. The given scheduler in
`firmware/src` and `reference/firmware/src` takes one clock reading per decision (`sched_due()` for
all items, and `sched_run()` for the slot it tests) so an overdue poll is not starved when the clock
moves on between two readings. Until `aq23` it compared two readings, and on a clock that advances
between them only the 1 s HMI slot fired. Neither Renode's shared clock nor the host twin showed it:
on both, the clock stands still between two readings in one turn of a machine.
`tests/host_twin/test_sched_clock.py` runs `sched.c` on a clock that moves on every reading. It does
not cover the order of the two lines in `main.c`; the flight on own clocks does. Not measured on
hardware.

`LAB_LEVEL=core` leaves F1, F3 and F5 out, and `corrupt-frame-rejected`, `busy-retry` and
`noise-resync` with them.

## What the starter fails

- Level 1 (18 of 30 pass): `level-band`, `level-hysteresis`, `level-invalid-hold`, `pump-overtemp`,
  `chlorine-band`, `dose-response`, `dose-clamp`, `dose-antiwindup`, `failsafe-dose`,
  `turbidity-interlock`, `interlock-invalid`, `alarm-word`.
- Level 2 (19 of 30 pass, 20 or 21 on some draws): `poll-coverage`, `poll-period`,
  `response-timeout`, `corrupt-frame-rejected`, `offline-detected`, `scada-mirror`, `chlorine-band`,
  `failsafe-dose`, `alarm-word`; `busy-retry` and `interlock-invalid` depend on the draw.

## Where people lose time

- The integrator starts at 0 instead of 190 mL/h: chlorine dips below 0.50.
- The valve opens on the first reading below 2.00 NTU, or the 2 s run on through invalid readings.
- `out->alarms = 0` drops the scheduler's bits 0, 5 and 6.
- `sched_alarm_changed()` is not called: the alarm arrives with the next 1 s write.

## A run

`AQL_SEED` draws phase, start level, storm and the two readings of F16; the entrypoint prints all of them and replays them. The
order is the kit's: trusted build, participant's build and suite in the sandbox, comparison of the
grader's files, draw, Renode, verdict. Exit 0 passed, 1 failed, 3 void: the platform failed and
nothing is said about the firmware. After a red build or suite there is no run and the other checks are
"not run".
