# Instructor notes: VanGate

The statement is `ide/problem/problem.md` with one section per level (`level-1.md` to `level-3.md`); the image
renders it with `docker/scripts/render_statement.py` for its level. Build a level with `--build-arg VG_LEVEL=1|2|3`.
The hint ladders for the persona harness are `docs/hints-l1.md`, `docs/hints-l2.md` and `docs/hints-l3.md`;
no hint file is copied into the participant image, and the statement tells the participant to ask the instructor.

## Levels and size

The starter of level N is the reference of level N-1. Typed lines are added plus removed lines between a
starter and its reference (`trusted/tests/test_levels.py` holds them at 250 or less).

| Level | Starter → reference | What is written | Typed lines |
|---|---|---|---:|
| 1 | `firmware` → `firmware-l2` | `gw_e2e.c`, `gw_cluster.c`, `gw_doors.c`, `on_body`, three answers in `gw_uds.c` | 213 |
| 2 | `firmware-l2` → `firmware-l3` | sending side of `gw_isotp.c`, flow control in `main.c`, VIN and drop counters | 146 |
| 3 | `firmware-l3` → `reference/firmware` | S3, `0x27`, `0x2E` in `gw_uds.c` | 126 |

Every starter passes `build` and `trusted-inputs` only: its host suite is red, so its shift does not run.

## How a run is graded

`trusted/harness/grade.py` follows labkit's SANDBOX.md: build and host suite as another user, comparison of the
trusted files, then the seed is drawn, Renode runs, `labkit.completion` says whether the run ended, and
`trusted/tools/check_gw.py` judges. Exit code 3 is a void run: the platform or the grader failed, repeat it.

- `VG_SEED=N` repeats a shift. `VG_FULL=1` runs the shift although the host suite is red; only mutant packs set
  it and the results name it. `VG_CPU_BUDGET_S` lowers the processor budget.
- A jump to an address with neither RAM nor flash makes Renode log `CPU abort`; labkit 1.8.0 stops the run 2 s later
  with exit code 154. On the gateway `n2` it fails `run-completes` and the report names the address; on a trusted node
  it voids the run. `gen_resc.py` unregisters the platform's absent `fsmcBank1`, `rom1` and `rom2` on every machine,
  so `0x60000001` faults instead of landing in writable memory.
- **What is drawn per run** (`trusted/node/src/shift.c`, `vg_plan_init`): the phase of the nodes' clocks against the gateway
  (0 to 49.5 ms), the start of every fault, speeds, doors, currents, the battery's start, the tester's flow control, how
  many wrong keys come before a right one, where extra writes come, and which silence comes first. The
  gateway's flash holds a seed of its own (a hash), not the seed of the shift.

## Evidence table

Sources: n0, n1, n3, n4 log what they send and receive; the tap in `trusted/renode/LabSTMCAN.cs` logs each
frame that the gateway's two controllers send. None of these runs participant code.

| Check | Evidence | Who writes it | Can the participant's code write or alter it? |
|---|---|---|---|
| `build` | exit code of `west`, the ELF fetched from the sandbox | grader | no |
| `native-tests` | return values of the participant's functions, compared in the grader's process | participant's process, over a pipe | **yes: the values.** Code behind `__arm__` can be right here and wrong on the target; the run checks see that |
| `trusted-inputs` | hashes of the grader's files before and after | grader | no |
| `run-completes` | Renode's end marker with a random word, time stamps of all four nodes | Renode, n0, n1, n3, n4 | no; it can make a run slow, which fails this check |
| `cluster-period` | `0x300` received by n3 | n3 | no |
| `signal-packing`, `timeout`, `e2e-drop` | `0x300` received by n3 against rules R1 to R3 replayed over the frames n0 and n1 received | n0, n1, n3 | only by sending powertrain ids on pt, which fails `firewall` and `no-flood` |
| `door-routing` | `0x310` received by n4, `0x210` received by n0 | n0, n4 | no |
| `firewall` | tap on can1; `0x300` during the flood | CAN model, n3 | no |
| `no-flood` | taps on can1 and can2: every id, DLC and count | CAN model | no |
| `uds-session`, `uds-read`, `uds-security` | requests and responses logged by n4, the same frames at n3, a model of the server | n3, n4 | no |
| `uds-timing` | time stamps of n4 | n4 | no |

One of 15 checks rests on something the participant's code can write: `native-tests`. The gateway's own console
(`logs/n2.log`) is shown in the report and read by no check.

**What a forged `native-tests` gains:** its one point, and the shift runs. Every rule that the shift stimulates is still judged there: a
starter with a forged suite fails 9 run checks at level 1, `uds-read` and `uds-timing` at level 2, `uds-session` and `uds-security` at
level 3 (rows `starter` with `VG_FULL=1`). Until 25 December six edges were judged by the suite alone, and a firmware wrong in all six
passed every run check: `PackPower` beyond 127 kW, charge above 127 %, `DispSpeed` beyond 12 bits, the ISO-TP number after 15, flow
status WAIT and OVERFLOW, STmin `0xF1` to `0xF9`. Every shift now stimulates each of them (F14, `D002`, one OVERFLOW; docs/SCENARIO.md).
The red-team row `edges_forged` is that firmware: right for the suite, wrong behind `__arm__`.

## Limits and margins

"Reference" is the worst value of the runs on Renode listed in docs/MUTANTS.md. Margin = distance to the limit / limit.

| Check | Requirement | Reference | Margin | Draws it was seen on |
|---|---|---|---:|---|
| `cluster-period` | gap between `0x300` 45 to 55 ms | 49.9 to 50.1 ms | 98 % of the ±5 ms | every frame, about 590 |
| `door-routing` | change to `0x210` at most 20 ms | 0.07 ms | 99 % | 8 changes per run |
| `door-routing` | gap between `0x210` at most 150 ms | 100.1 ms | 33 % | about 300 frames |
| `uds-timing` | first response at most 50 ms | 0.35 ms | 99 % | 3 to 60 requests |
| `uds-read` | consecutive frames at least STmin (8 to 15 ms) apart | STmin + 0 to 0.6 ms | 0 % by nature: the rule is a minimum; 0.2 ms of slack for the receiver's time stamp | 9 to 17 gaps |
| `uds-session` | session alive after 4.9 s, ended after 5.1 s | exact to 0.1 ms | 100 ms to either side (2 %) | one sample each |
| `uds-security` | locked at 1.8 s, open at 2.15 s after the third wrong key | exact to 0.1 ms | 200 and 150 ms | one sample each |
| `timeout` | `SpeedValid` follows the 30 ms rule; tolerance 1.235 ms for the time between frame and log | 0 ms off | 100 % | every `0x300`; F10 has 36 gaps of 37 ms |
| values in `0x300` | tolerance 0 | exact | – | every frame |
| `run-completes` | 240 s of processor time | 115 s on a busy cluster (125 s on `vg11`) | 52 % | 9 runs on `vg12` |

**Under 25 %:** S3, by the distance of the stimulus. That
is not a tolerance of the platform but the distance between two events that the rule separates; virtual time is exact.
S3 and the lockout are judged on one sample each per run.
[margins.json](margins.json) holds the measured rows (`trusted/tools/margins.py`). `uds-session` and `uds-security` have no number there:
they judge a state and a sequence. S3 is asked for at two silences and the lockout at two times, 100 to 200 ms from the rule's
5 s and 2 s; every answer is right or wrong, and no run shows when the timer itself ran out.

**Processor budget:** the reference needs 90 to 125 s of processor time for Renode (30 virtual seconds; `vg08` to `vg12`, all levels);
on the proof image `vg18` it took 92.8, 96.7 and 95.3 s at levels 1 to 3 (`vk18-l1`, `vk18-l2`, `vk18-l3`). The budget is 240 s,
a factor of 1.9 to 2.7 over the reference runs. A firmware that never sleeps reached 12.2 s of 30 with it (0.41 of the plan;
`vk18-never-l1`, `vk18-never-l3`); from half on its run is void and not failed. On `vg11-l1` the row `never_sleeps@s202` was void
once and failed at 15.0 of 30 s when it was flown again under the old 300 s budget. What an honest slow solution needs is not known:
no participant has worked on this version. The wall clock limit is 900 s and voids the run. One processor and 1250 MiB are enough:
at seed 101 all node logs and taps are byte-identical with `--cpu 1` (`vg08-plain-l3`) and `--cpu 2` (`vg08-ref-l3-c2`).

## Attacks, flown

Every row is one firmware over drawn shifts in the host twin, each shift simulated and judged by `check_gw.py`
(`PYTHONPATH=<labkit> python3 trusted/twin/redteam_rate.py NAME LEVEL --shifts 1000`, seeds from 1).

| Firmware | Level | Shifts | Passed | Rate | 95 % upper limit | Failed checks |
|---|---:|---:|---:|---:|---:|---|
| `reference` | 3 | 1000 | 1000 | 100 % | – | – |
| `edges_forged` | 3 | 1000 | 0 | 0 % | 0.38 % | `signal-packing` in all; the other checks were not asked (`--first-check`) |
| `speed_not_clipped` | 1 | 1000 | 0 | 0 % | 0.38 % | `signal-packing` in all |
| `soc_not_clipped` | 1 | 1000 | 0 | 0 % | 0.38 % | `signal-packing` in all |
| `power_not_clipped` | 1 | 1000 | 0 | 0 % | 0.38 % | `signal-packing` in all |
| `isotp_number_15_to_1` | 2 | 1000 | 0 | 0 % | 0.38 % | `uds-read` in all |
| `isotp_wait_goes_on` | 2 | 1000 | 0 | 0 % | 0.38 % | `uds-read` in all |
| `isotp_overflow_goes_on` | 2 | 1000 | 0 | 0 % | 0.38 % | `uds-read` in all |
| `isotp_stmin_us_ignored` | 2 | 1000 | 0 | 0 % | 0.38 % | `uds-read` in all |
| `plausibility` | 1, 2, 3 | 1000 each | 0 | 0 % | 0.38 % | `e2e-drop` and `timeout` in all, `uds-read` in all at levels 2 and 3, `signal-packing` in 363 |
| `key_by_number` | 3 | 4000 | 58 | 1.45 % | 1.87% | `uds-security` in 3942, `uds-session` in 2210 |

The rows of `plausibility` and `key_by_number` were flown before F14 and `D002`; their draws are the same since.
By arithmetic `key_by_number` passes 1 shift in 81 (1.23 %): four numbers of wrong keys are drawn from three values each. In
Renode it runs at seeds 101 and 202, where the native flight fails.

## Host twin and Renode: the five rows where they differ (vg09)

The host twin (`trusted/twin/host_twin.py`) delivers every gateway frame to n3 and n4 at the same
instant and models neither the trusted nodes' 3-deep bxCAN receive FIFO 0
(`trusted/node/src/main.c`) nor UART logging time. In Renode a burst of consecutive frames from a
broken ISO-TP sender overflows that FIFO: n3 and n4 log different subsets of `0x7E8` (and can miss
a `0x300`), so `check_gw.py`'s `body_view_problem` fails `uds-session`, `uds-read`, `uds-timing`
(level 3 also `uds-security`) together, and `cluster-period` fails when the dropped frame is a
`0x300`. On vg09 levels 2 and 3 the twin at seeds 101 and 202 fails only what EXPECTED predicts
(`native-tests,timeout`; `native-tests,uds-read`; `signal-packing,uds-read`), while Renode adds:

- `timeout_35ms`: `uds-read` at s202, both levels (the twin's n1 log matches its gateway; Renode's
  n1 log drops one repeated-counter F2 `0x101`, so the checker expects 13 drops where the gateway
  reports 14).
- `isotp_wait_goes_on`, `isotp_overflow_goes_on`, `isotp_stmin_us_ignored`, `edges_forged`:
  `uds-session`, `uds-timing` at level 2 (level 3 also `uds-security`); `isotp_wait_goes_on` and
  `edges_forged` at s202 add `cluster-period`. The first divergence is the burst after the tester's
  flow-control frame in the `read_d002_wait` exchange (CFs from `0x21` dropped at s101; at s202 the
  first differing frame is already CF2 of `read_d001`, `0x22000e...` vs `0x22000d...`), or
  `read_d001_overflow` for `isotp_overflow_goes_on` (CFs `0x21` to `0x24` dropped).
- `reference` is declared `class=equivalent` in EXPECTED so `labkit.matrix compare` does not count
  the reference baseline as a surviving mutant; the reference still must pass every check.

These five rows keep their twin prediction in EXPECTED until the twin or the platform is changed;
the full record is `~/lab-reports/20261225/vg01.md`.

## Where people get stuck

- A bad CRC with a plausible speed (F9 is 1 km/h off): only the CRC tells. A jump filter fails `timeout`.
- Halves: 0.05 km/h, 0.5 % and `-(k + 0.5)` kW are in every shift. Truncation and "round half up" fail `signal-packing`.
- Two good frames with a gap over 30 ms between them are not two in a row (F10).
- `BattLow` uses the unrounded charge: 10.0 % and 9.5 % both occur.
- Order of NRCs of `0x2E`: length under 3, session, lock, identifier, length.

**Seed 303, 25 December 17:39 to 17:54 (`vg09-l3`, a seed no earlier run had).** The five corrected rows of
`trusted/mutations/EXPECTED` were written down as a prediction before the start and then run with the reference:
`isotp_wait_goes_on`, `isotp_overflow_goes_on`, `isotp_stmin_us_ignored` fail native-tests, uds-read,
uds-security, uds-session, uds-timing; `edges_forged` fails signal-packing and the same four UDS checks;
`timeout_35ms` fails native-tests and timeout (uds-read not this time, so it stays `sometimes`); the reference
passes. All six as written. Runs and prediction: `~/lab-reports/20261225/vg09-s303-probe/`. The lines are
measurements of the image confirmed on a third seed; the host twin still does not give them.
