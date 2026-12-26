# CarpatSat for the instructor

What the grader looks at, who can write it, which runs void, and how far the reference stays
from each limit. How the bench works is in [TRUSTED.md](TRUSTED.md); the design is in the
hub's `factory/plans/carpatsat/SPEC.md`; margins are in [margins.json](margins.json).

## Evidence: who writes it

The OBC reaches the trusted side only through CAN frames. `bus.log` (power board, orbit and
ADCS physics, payload currents) and `radio.log` (ground commands and reassembled telemetry)
are written by the two trusted nodes with ELFs built into the image; the OBC's USART2
(`obc.log`) is shown to the participant and never read by a check. `driver.log` is written by
the grader's power-cut hook; `plan.json` by the generator from the drawn seed.

| Check | Requirement | Trusted evidence source (file and line kind it reads) | Can the firmware write it? |
|---|---|---|---|
| `build` | - | `west build` exit code and the ELF fetched from the sandbox | No. No ELF, no pass |
| `native-tests` | - | Host suite of the pure functions through `labkit.hostjudge`: the trusted driver in `trusted/native/driver.c` returns raw values and `trusted/native/suite.py` judges them outside the participant's process | No. Their functions give raw values, not a verdict |
| `trusted-inputs` | - | SHA-256 of `/workspace/harness`, `/workspace/scripts` and `/opt/labkit` before and after the build; quick records of the SDK | No. The build runs as another user |
| `run-completes` | - | Renode exit code, the end-marker file `LABKIT_END_FILE`, `bus.log` and `radio.log` `END txerr=` | No. They can end the run early and then fail it |
| `hk-packets` | R1, R2 | `radio.log` `TELEM len=17 data=<hex>` (service 2) and `ACK`; header fields and timestamps are from the reassembled raw bytes | No. Only by the packets sent; the ground reassembles and logs them |
| `hk-truth` | R3 | `radio.log` `TELEM` HK fields against `bus.log` `EPS`, `RATE` and `RX id=0x200` timestamps and values | No. The unit values are the trusted bus's |
| `commands-accepted` | R4 | `radio.log` `CMD n=... t=...` and `ACK counter=... code=...` times; accepted effects are held by `safe-mode` R8 and `mode-logic` R10 | No. Only by the answer time |
| `commands-refused` | R5, R6 | `radio.log` `CMD ... expect=<code>` against `ACK ... code=<code>` and the counter window; HK `last_counter` | No. Only by the code sent |
| `safe-mode` | R7, R8 | `bus.log` `EPS ... soc_mp=<true charge> rep_u8=` and `RX id=0x200` switch frames; `radio.log` ACK of the SET_MODE commands | No. True charge and switch effect are the bus's |
| `mode-logic` | R9, R10 | `bus.log` `EPS`, `RATE id=0x110` and `RX id=0x200`; `radio.log` HK `mode=<n>` | No. Only by the switches and HK mode it actually sends |
| `bus-discipline` | - | `bus.log` `RX id=0x...`, `RXERR`, `violation=1` and frame times (power-cut intervals from `driver.log` `HOLD ... release_ms=` taken out); `radio.log` `violation=1` | No. Only by the frames it really sends |
| `energy-floor` | R11 | `bus.log` `EPS ... soc_mp=` after the first NOMINAL in `radio.log` HK / shadow mode; a NOMINAL HK and an ended eclipse are required | No. True charge is integrated by the bus |
| `payload-yield` | R12 | `bus.log` `EPS payload=` and `pay_w=` seconds against `cs_best.best(draw_energy(seed))` | No. Only by the payload switch it sends |
| `power-cut` | R13 | `driver.log` `HOLD idx=... t_ms=... release_ms=... held=1` from the trusted hook; `radio.log` ACK/HK and sequence counts across the cuts | No. The hook resets the machine and flips the MRAM bit |
| `latch-up` | R14 | `bus.log` `EPS ... pay_w=` (56 = 5.6 W latch-up, 45 = inrush, 40 = 4.0 W) and `RX id=0x200` payload switch; transients judged where `cs_best.switch_off_level` says no planner had reason | No. The bus injects the latch-up |
| `adcs-recovery` | R15 | `bus.log` `EVT name=adcs_gap`, `EVT name=adcs_silence`, `RATE id=0x110` and `RX id=0x200` ADCS bit | No. The bus silences the ADCS and measures the switch |

**Checks whose evidence the firmware can write: 0 of 16.** What the OBC prints is shown and not
read. `native-tests` is judged at both levels (66 cases at level 1, 105 at level 2); a red host
suite ends the run before Renode starts and the other checks are not run.

## Void rules (exit code 3)

A run is void when the grader's instrument could not judge it. `results.json` has `void: true`,
`verdict: "void"`, `passed: false` and `infrastructure_error: {text, t, events}`; unjudged checks
have `passed: null` and count neither for nor against the score; the report says the platform
could not judge the run and quotes the text and run id.

- `check_run.py` returns problems: `bus.log` or `radio.log` has no `END` line, the number of EPS
  reports differs from the drawn plan, the battery replayed from the seed and the logged report
  times and switches differs from `bus.log`'s true charge by more than 0.1 points, or at level 2
  the power-cut hook logged `ERROR` or did not hold both cuts (`held=1`, indices 1 and 2). The
  replay uses the logged report times and order as well as the switches (SPEC section 5).
- `labkit.completion` blames the platform: Renode hit the wall-clock limit, crashed, ended with
  a non-zero code or did not write its end marker, or a trusted node never booted or (when the
  firmware cannot reach it) did not log its `END` line.
- `labkit.sandbox` raises `SandboxError`, or an exception in the grader's own code occurs; the
  grader records the text and writes the void result.
- A check whose instrument failed is not judged and the run is void; a validator never turns
  its own failure into a pass or a fail.

Not void: the processor budget or output limit used up, or a trusted node the firmware can
reach stopping after boot — those fail `run-completes` (exit 1). A situation the check needed
that did not occur (no payload time, so no latch-up; no NOMINAL) fails its check with that
reason; it is not skipped. The same binary void twice is a finding in `results.json` and stays
void. A void run proves nothing about the firmware; repeat it.

## Margins

Written by `python tests/margins.py --runs` from the reference rows of the two `lab batch`
packs on the cluster (seeds 1, 2, 3 and the seed 1 repeat at each level), in the format of
SCENARIO_CONTRACT.md. Numbers with units: [margins.json](margins.json).

<!-- margins -->
| Check | Quantity | Limit | Worst, level 1 | Worst, level 2 | Smallest margin |
|---|---|---|---|---|---|
| `hk-packets` | HK period jitter | < 100 ms | 19 | 19 | 81% |
| `hk-packets` | wrong packet headers or lengths | < 0 packets | 0 | 0 | 0% |
| `hk-truth` | stale value age | < 300 ms | 55 | 94 | 69% |
| `commands-accepted` | ACK latency | < 250 ms | 60 | 68 | 73% |
| `commands-refused` | wrong answer codes | < 0 wrong answers | 0 | 0 | 0% |
| `commands-refused` | counter window errors | < 0 wrong answers | 0 | 0 | 0% |
| `safe-mode` | SAFE trip latency | < 400 ms | 49 | 49 | 88% |
| `safe-mode` | leave SAFE latency | < 500 ms | 49 | 49 | 90% |
| `mode-logic` | wrong mode packets | < 0 wrong packets | 0 | 0 | 0% |
| `mode-logic` | switch latency | < 500 ms | 49 | 49 | 90% |
| `bus-discipline` | longest 0x200 gap | < 600 ms | 500 | 500 | 17% |
| `bus-discipline` | most OBC frames in a second | < 60 | 20 | 20 | 67% |
| `energy-floor` | lowest true charge after NOMINAL | > 50 % |  | 55.303 | 11% |
| `payload-yield` | payload share of best | > 50 % of best |  | 71.9 | 44% |
| `power-cut` | recovery after a power cut | < 2000 ms |  | 1020 | 49% |
| `latch-up` | payload off after latch-up | < 500 ms |  | 16 | 97% |
| `adcs-recovery` | ADCS off after silence | < 800 ms |  | 534 | 33% |
<!-- /margins -->

The cluster rows of item 6 were `cs09-l1b` (reference seed 1 twice, seed 2) and `cs09-l2b`
(reference seed 1 twice, seeds 2 and 3) at commit `3f1111ff`: 3 and 4 reference draws per
level. Exact limits (`limit` 0, `scale` 1) sit at 0 by construction and show margin 0 %. The
bus-discipline keepalive gap is 500 of 600 ms (17 %) because the switch frame is kept alive
every 500 ms. The 1000-seed native reference of cs07/cs08 went closer than any of these four
rows: R11 bottom 51.99 % at seed 660 (margin 4.0 %), R12 worst 60.0 % at seed 660 (margin
20.0 %), R3 worst 99 ms level 1 and 201 ms level 2. They are reported as measured.

## What a solution takes

The level 1 reference is `reference/firmware` (four modules); the level 2 reference adds
`reference/level2` (`planner.c`, `record.c`, `fault.c`). The stand-in starter at level 1 has the
given files and four empty modules; at level 2 it is the level 1 reference plus the given
planner and the do-nothing record and fault files. The staged reference passes 1000 of 1000
native seeds at both levels (cs07, cs08).

`CS_SEED` replays a drawn seed. `CS_RUN_ANYWAY=1` runs the emulation after a red host suite (mutant
packs only; `run.matrix_only` says so).
