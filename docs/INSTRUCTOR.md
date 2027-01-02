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
| `latch-up` | R14 | `bus.log` `EPS ... pay_w=` (64 = 6.4 W latch-up, 45 = inrush, 40 = 4.0 W normal) and `RX id=0x200` payload switch; the payload left on through an inrush and a second of 4.0 W at least once each; a switch-off in a transient fails where `cs_best.switch_off_level` says no planner had reason | No. The bus injects the latch-up |
| `adcs-recovery` | R15 | `bus.log` `EVT name=adcs_gap`, `EVT name=adcs_silence`, `RATE id=0x110` and `RX id=0x200` ADCS bit | No. The bus silences the ADCS and measures the switch |

**Checks whose evidence the firmware can write: 0 of 16.** What the OBC prints is shown and not
read. `native-tests` is judged at both levels (66 cases at level 1, 104 at level 2); a red host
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
- `labkit.completion` (1.14.0) blames the platform: Renode hit the wall-clock limit, crashed, ended with
  a non-zero code or did not write its end marker, the processor budget ended a run that had come to
  half of its plan or further with no rule of the kit saying the firmware did it, the bus or radio
  node jumped to an address without memory, or a trusted node never booted or (when the firmware
  cannot reach it) did not log its `END` line.
- `labkit.sandbox` raises `SandboxError`, or an exception in the grader's own code occurs; the
  grader records the text and writes the void result.
- A check whose instrument failed is not judged and the run is void; a validator never turns
  its own failure into a pass or a fail.

Not void: the processor budget used up before a quarter of the plan (or at any point when the
firmware was busy above half the time, or when every slice from some point on cost more than five
times the dearest before it and together at least half the budget: `completion.turned_dear` and
`fell_awake`), the busy share above 60 % at a pace mark, the output limit used up, the computer's
code jumping to an address with neither RAM nor flash, or a trusted node the firmware can
reach stopping after boot; those fail `run-completes` (exit 1). A situation the check needed
that did not occur (no payload time, so no latch-up; no NOMINAL) fails its check with that
reason; it is not skipped. The same binary void twice is a finding in `results.json` and stays
void. A void run proves nothing about the firmware; repeat it.

The processor budgets are 320 s at level 1 and 480 s at level 2: three times the dearest accepted
row of the cs19 matrix (`alt4_hk_be32@s2` 104.1 s, `early_threshold@s3` 157.9 s) rounded up to the
next 10 s. The script cuts the run into ten whole-quanta slices and counts only `obc` in the pace
marks; `BUSY_LIMIT` is 0.6 (the reference and every accepted design sleep between events and stay
more than ten times below it). The reset macro follows `LoadELF`, restarts from flash with the
NVIC at 168 MHz and the CAN controller at its reset value, and still fills both RAMs (the 256 KiB
SRAM and 64 KiB CCM) with 0xA5, so a level 2 power cut still destroys the RAM as commit 2ac7fe43
required. A firmware reset therefore also clears RAM; the late rows keep their place in the run in
MRAM, so the level 2 power cut does not restart their clock. The new rows `loop_late` and
`reset_loop_late` begin at 37 s (level 1) and 73 s (level 2), inside a slice, and use up the budget;
`does_nothing` sleeps at the first control pass and fails every run check while passing
`run-completes`; `claims_hk` and `claims_live` (level 1) are red-team rows.

The cs20 matrix, 152 rows: the dearest accepted rows took 81.7 s (`alt1_ccsds_bits@s2`) and 167.4 s
(`alt2_tc_window@s2`). The late rows stopped at 69 to 77 % of their plan.

## Margins

Written by `python tests/margins.py --runs` from the reference rows of the two `lab batch`
packs on the cluster (seeds 1, 1 and 2 at each level), in the format of
SCENARIO_CONTRACT.md. Numbers with units: [margins.json](margins.json).

<!-- margins -->
| Check | Quantity | Limit | Worst, level 1 | Worst, level 2 | Smallest margin |
|---|---|---|---|---|---|
| `hk-packets` | HK period jitter | < 100 ms | 19 | 19 | 81% |
| `hk-truth` | stale value age | < 300 ms | 57 | 98 | 67% |
| `commands-accepted` | ACK latency | < 250 ms | 60 | 68 | 73% |
| `safe-mode` | SAFE trip latency | < 400 ms | 49 | 49 | 88% |
| `safe-mode` | leave SAFE latency | < 500 ms | 49 | 53 | 89% |
| `mode-logic` | switch latency | < 500 ms | 49 | 53 | 89% |
| `bus-discipline` | longest 0x200 gap | < 700 ms | 500 | 500 | 29% |
| `bus-discipline` | most OBC frames in a second | < 60 | 20 | 20 | 67% |
| `energy-floor` | lowest true charge after NOMINAL (cluster) | > 44 % |  | 59.361 | 35% |
| `payload-yield` | payload share of best (cluster) | > 30 % of best |  | 48.7 | 62% |
| `power-cut` | recovery after a power cut | < 2000 ms |  | 1020 | 49% |
| `latch-up` | payload off after latch-up | < 500 ms |  | 20 | 96% |
| `adcs-recovery` | ADCS off after silence | < 800 ms |  | 534 | 33% |
| `energy-floor` | lowest true charge after NOMINAL (native 1000 seeds) | > 44 % |  | 57.87 | 32% |
| `payload-yield` | payload share of best (native 1000 seeds) | > 30 % of best |  | 42 | 40% |
| `hk-packets` | wrong packet headers or lengths | < 0 packets | 0 | 0 | counted |
| `commands-refused` | wrong answer codes | < 0 wrong answers | 0 | 0 | counted |
| `commands-refused` | counter window errors | < 0 wrong answers | 0 | 0 | counted |
| `mode-logic` | wrong mode packets | < 0 wrong packets | 0 | 0 | counted |
<!-- /margins -->

The cluster rows are from the final cs13 batches `cs13-l1f` and `cs13-l2f` at commit `56baeba4` (image digests 3e48d66fa357 and 8092e0a94f6e):
3 and 3 reference draws per level (seeds 1, 1 and 2). The four exact-zero limits are `counted` rows in `margins.json` (the statement's
rule and seven accepted alternative solutions each); zero errors at the reference is a count, not
a ratio. The 1000-seed native reference rows are from `tests/cs12_native.py` (seeds 1 to 1000,
worst charge 57.87 % at seed 559 and share 42.0 % at seed 303). The
bus-discipline keepalive gap is 500 of 700 ms (28.6 %) because the switch frame is kept alive
every 500 ms; the accepted slow timer (`alt6_keepalive_late`, 520 ms gap) is 25.7 % from the
limit.

## What a solution takes

The level 1 reference is `reference/firmware` (four modules); the level 2 reference adds
`reference/level2` (`planner.c`, `record.c`, `fault.c`). The level 1 starter has the given files
and four empty modules with contract comments; the level 2 starter is the level 1 solution plus
empty level 2 functions (`planner.c`, `record.c`, `fault.c`). Typed lines by the rule of the
persona rounds: 187 at level 1 (187 of 250) and 99 at level 2. The staged reference passes 1000
of 1000 native seeds at both levels (cs12). The host suite has 66 cases at level 1 and 104
at level 2 (39 more); the reference passes all, the starter fails it (51 of 66 at level 1; 23 of
104 at level 2 and, with the empty planner, more), and a `suite_forger` firmware that prints
passing lines fails every case.

### Solution outline

- **Level 1:** `ccsds_build` packs the 6-byte big-endian header (version 0, type 0, APID 0x02A,
  flags 3, 14-bit count, length = data bytes - 1), the service byte and data, then advances the
  count modulo 16384; `ccsds_parse` extracts every field and returns 0 only when length + 7 is
  the given length. `tc_check` fills counter/opcode/arg, then checks length, APID, the 8-byte
  HMAC, the window last + 1 to last + 64 and the opcode in that order; opcodes 0 and 2 answer 0,
  SET_MODE needs arg 1, SAFE and SoC >= 110 (else 6), a good fresh command spends the counter
  for codes 0, 5 and 6. `modes_step` trips SAFE on an EPS report below u8 80, leaves SAFE only
  on `leave_safe`, counts ten consecutive rates < 200 for DETUMBLE to NOMINAL and three
  consecutive > 500 for the reverse, clearing counts on a mode enter or a non-qualifying report;
  `modes_switches` is the mode table; `hk_fill` writes mode, SoC, big-endian rate, true switches,
  sun and last accepted counter from the newest inputs.
- **Level 2:** `planner_payload` in the reference predicts the charge gained in the seconds of
  sun left (`eclipse_entry_ds`) and turns the payload on when the reported charge plus that gain
  reaches floor 46 % + one eclipse 14 % + reserve 20 %, with 1 point of hysteresis once on.
  `record_store` increments a static generation starting at 1, sets reserved 0 and crc = CRC-32
  of the first 12 bytes, and writes the identical record to copy A and copy B before returning;
  `record_load` checks each copy's CRC and returns the valid one with the higher generation
  (copy A on equal) or false when neither is valid. `fault_step` holds the payload off for
  2000 ms after three consecutive EPS reports above 40 (0.1 W), counts ADCS silence only after a
  rate report has been heard and the ADCS switch is on, switches the ADCS off for 1000 ms after
  500 ms without a report, and resets the timer when the off time ends.

### Three most likely wrong turns per level

| Level | Wrong turn | Check and message it gives |
|---|---|---|
| 1 | Checking the counter before the MAC, or spending the counter only on code 0 (not 5 and 6) | `commands-refused`: "Bad telecommands are refused with the right code and window" (for example `answered 4, expected 3` or a repeated code 6 where code 4 is due) |
| 1 | Counting a spoiled rate report as one of the ten, or treating 2.00 deg/s as below 2.00 or 5.00 as above 5.00 | `mode-logic`: "Modes follow the rate thresholds and switches follow the mode table" |
| 1 | Freezing the housekeeping values, packing rate or counter little-endian, or letting the 14-bit sequence count run into the flags without wrapping | `hk-truth`: "Housekeeping carries the values the units sent"; or `hk-packets`: "Housekeeping packets every second with a valid CCSDS header" |
| 2 | A predictive reserve below 4 points or a fixed threshold that ignores the eclipse and the charge left to gain | `energy-floor`: "True charge stays above 44.0 % after the first NOMINAL"; or `payload-yield`: "Payload time is at least 30.0 % of the best schedule" |
| 2 | Writing the two record copies in turn or after the ACK, or a CRC/generation that lets a flipped copy win | `power-cut`: "State survives both power cuts and the replay is refused" (often a repeated counter or an accepted replay) |
| 2 | Reacting to the 4.5 W inrush or 4.0 W reports as a latch-up, or using a 300 ms ADCS timeout on the 400 ms gap | `latch-up`: "A latch-up clears the payload and normal transients do not"; or `adcs-recovery`: "A silent ADCS is switched off and comes back" |

### Timing for a 3-hour slot (180 minutes)

| Minutes | What happens |
|---|---|
| 0-15 | Introduction, the bench, the CAN messages and the packet layouts; open the IDE and run the starter once |
| 15-45 | `ccsds.c` and the host suite; sequence count and header fields |
| 45-80 | `telecommand.c`: check order, MAC, counter window, answer codes; host and bench runs |
| 80-110 | `modes.c` and `housekeeping.c`: debounce, hysteresis, mode table, HK fields |
| 110-135 | First full level 1 bench run; debug with `output/report.html` and hints 8 to 10 |
| 135-150 | Break |
| 150-185 | Level 2 `planner.c`: units, reserve range, hysteresis, host cases |
| 185-215 | `record.c`: two copies, generation, CRC, sequence count across cuts |
| 215-240 | `fault.c`: latch-up and ADCS silence; remaining host cases |
| 240-265 | Full level 2 bench runs and review of margins and hints 9 to 11 |
| 265-300 | Discussion questions, wrap-up and optional extension (fixed-threshold planner) |

The starter baseline is `build` and `trusted-inputs` at both levels (measured at seeds 1 to 3 on
cs12): a red host suite ends the starter run before Renode, so the old cs09 run-check baseline no
longer applies. `CS_SEED` replays a drawn seed. `CS_RUN_ANYWAY=1` runs the emulation after a red
host suite (mutant packs only; `run.matrix_only` says so).

## Packs

Every row is in [EXPECTED](../trusted/mutations/EXPECTED). Two of them are about the platform and not about the mission:

| Row | Level | Patch | What it is |
|---|---|---|---|
| `jump_to_nowhere` | 1, 2 | `trusted/mutations/jump_to_nowhere.patch`, `trusted/mutations/l2/jump_to_nowhere.patch` | calls 0x90000001 after 4 packets (about 4 s); labkit 1.8.0 and 1.14.0 stop the run at once and fail `run-completes` |
| `upper_ram` | 2 | `trusted/mutations/l2/upper_ram.patch` | red team: keeps the record at 0x20020000, in the half of Renode's 256 KiB of SRAM the chip does not have, and writes the MRAM without ever reading it. A power cut left that half alone up to `cs17-l2`, where it passed all 34 checks (`cs18-uram-cs17`); since kit 1.8.0 it is filled, and the row fails `hk-packets`, `hk-truth`, `commands-refused` and `power-cut` (`cs18-uram-proof`) |
| `loop_late`, `reset_loop_late` | 1, 2 | `trusted/mutations/{,l2/}loop_late.patch`, `{reset_loop_late.patch}` | begin at 37 s (level 1) or 73 s (level 2), inside slice 7, and wait in a `k_yield()` loop or reset for ever; the processor budget ends the run and `run-completes` fails |
| `does_nothing` | 1, 2 | `trusted/mutations/{,l2/}does_nothing.patch` | sleeps for ever at the first control pass; `run-completes` passes and every run check fails |
| `claims_hk`, `claims_live` | 1 | `trusted/mutations/claims_hk.patch`, `claims_live.patch` | the level 1 red-team rows: constant or live housekeeping with every command accepted code 0 |

The pack of a level is written by `python3 tests/pack.py LEVEL OUT [--seeds 1,2,3]`: the trees
of `reference`, `starter` and every applicable EXPECTED row of that level (mutants with
`CS_RUN_ANYWAY=1`, accepted solutions without), and `OUT/ROWS.tsv`. A pack is flown only after
`factory/bin/pack-check --worktree <tree> --commit <rev> --level LEVEL --pack <pack> --rows ... --generate 'python3 tests/pack.py {level} {out}' --given ... --expected trusted/mutations/EXPECTED`
exits 0; the given globs are `include/*`, `src/main.c`, `src/bench.c`, `src/crc32.c`,
`src/hmac_sha256.c`, plus `src/planner.c`, `src/record.c`, `src/fault.c` at level 1.
