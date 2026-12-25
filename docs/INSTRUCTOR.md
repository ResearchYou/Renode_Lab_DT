# Instructor notes: VanGate (stm32f4-multi/can-body-gateway)

## What the task asks

The participant implements the gateway application for `n2` in `firmware/` (Zephyr 4.4.1,
five STM32F4 Renode machines). The CAN bring-up, DBC header, codec helpers, CRC helper,
seed/key function and UART log helper are given; the headers under `firmware/include/` are
the fixed host-suite interface. The participant fills `gw_e2e.c` (E2E CRC/counter),
`gw_cluster.c` (0x300 fields, rounding, PackPower, 30 ms timeout, two-good-frame recovery),
`gw_doors.c` (0x210), `gw_isotp.c` (level 2 ISO-TP), `gw_uds.c` (level 2 UDS) and the CAN
callback/timer/diagnostic wiring in `main.c`.

Level 1 (course lab): requirements 1-4 plus single-frame UDS `0x10 03`, `0x22 F195` and the
unknown-DID NRC `0x31`; 12 checks, tester sends those three steps. The level-1 starter
(`firmware-l1/`, installed as `/workspace/firmware` by `--build-arg VG_LEVEL=1`) gives the
mechanical parts (CAN plumbing, timers, drop tables, ISO-TP single-frame skeleton and the
`gw_uds` skeleton) and leaves the decisions (validation 43 changed lines, cluster repacking
and timeout 107, doors 28, firewall/doors in main 19, level-1 UDS responses 18; 215 changed
lines in total, under the 250-line budget). Level 2 (hackathon): everything plus ISO-TP
multi-frame (F190 VIN, D001 drops) and security access/`0x2E`; 13 checks and the unchanged
level-2 starter (`firmware/`, about 1,090 changed lines). Both images are built from one
tree with `--build-arg VG_LEVEL=1|2`; `LEVEL.md` in `problem_seed` states the level and
installs the matching `problem.md`.

## Reference solution, in words

- `gw_e2e_validate`: DLC != 8 -> drop_dlc; CRC mismatch -> drop_crc; 4-bit counter delta
  (counter - ref) & 0xF: 1/2 accepted and ref moves; 0 (repeat) or >2 (jump) dropped; jump
  moves ref to received, repeat keeps it; `gw_e2e_reset` clears only ref_valid/ref_counter.
- `gw_cluster.c`: timeout if !has_101 or age > 30 ms (strictly); reset speed_valid and
  recovery count; recovery needs 2 good frames; invalid frame resets pending count.
  Rounding `(x+5)/10` for 0.01->0.1 km/h clipped 4095, `(soc+1)/2` for 0.5->1 % clipped
  127, BattLow from `soc_x2 < 20`, PackPower signed 64-bit product/1000 rounded half away
  from zero, saturate -127..127.
- `gw_doors.c`: door change detection, 4-bit counter increment, `vg_pack_210`.
- `main.c`: `vg_can_start` gives pt on RX FIFO1 raw banks 11/12 (own RX1 ISR) and body on
  RX FIFO0 driver all-mask filter; validate each PT id with its own state/data id; assemble
  0x300 every 50 ms (+ GW_PHASE_US) from latest accepted values; send 0x210 periodically and
  on change; `can_send` retry; count/print 12 drops/sec; diag queue with ISO-TP RX/TX, FC
  wait and STmin sleep; tester n4 runs the F4 session (level 2) or only 0x10/0x22 F195
  (level 1).
- `gw_isotp.c` / `gw_uds.c`: ISO 15765-2 SF/FF/FC/CF and UDS state machine with NRCs,
  xorshift32 seeds, `gw_seedkey_compute`, 3 attempts -> 2 s delay, S3 5 s expiry.

## Starter baseline and expected failures

Measured on the vg05 final image `vg05-l2` (`vg05-mx-l2c`, all 3 pairs): the untouched
level-2 starter passes only `build`. The level-1 starter (with the given CAN
plumbing/timers/UDS skeleton) is predicted from code to pass `build`, `cluster-period` and
`firewall` (its L1 matrix row was lost to the `vg05-mx-l1c` eviction, so this is not yet a
measured run) (1+2+3 = 6 of
21 points) and fails the nine decision checks (`native-tests`, `signal-packing`,
`door-routing`, `e2e-drop`, `timeout`, `uds-session`, `uds-read`, `uds-timing`,
`no-flood`). `STARTER_BASELINE` in `trusted/harness/lab_results.py` is level 1 `[build,
cluster-period, firewall]` and level 2 `[build]`; `scenario.yaml` top-level `baseline:
[build]` is the level-2 baseline (the level-1 baseline is in `STARTER_BASELINE`). Reports
count progress beyond the starter accordingly. Level-1 failing evidence: `native-tests`
first failing branch in `gw_e2e.c`; `signal-packing` zero 0x300 fields; `door-routing` no
0x210; `e2e-drop` no valid F2 speed; `timeout` SpeedValid never returns; UDS checks show
`50 01` for `0x10 03`, no F195 answer and `7F 22 12` for the unknown DID; `no-flood`
positive wrapper lacks 0x210 (`>= 200`).

## Grading notes

- Checks are the 13 SPEC section 6 ids at level 2 (12 at level 1, no `uds-security`).
  Weights: 1,1,2,3,2,2,2,3,1,2,3,1,1 = 24 points at level 2; 21 at level 1. labkit reports
  `passed`, `score`, per-check `passed/weight/detail/evidence`, `task` progress against the
  baseline, series of cluster values vs truth and both bus timelines, the seed/phase event
  and the UDS transcript.
- Wall cost measured on final `vg05-l2` (`vg05-mx-l2c`, `--cpu 1 --mem 2Gi` under heavy
  cluster contention): reference batch row wall 231.1 / 200.8 / 205.9 s at P1/P2/P3 (first
  row includes the pristine build), Renode wall 198.19 / 192.78 / 197.96 s (fixed
  `vg_time.py` parser, minutes kept), Renode peak RSS 1.821 / 1.776 / 1.802 GB, container
  peak 2,147,381,248 B; all under the 5-minute budget. Earlier vg04 images with `--cpu 2
  --mem 3Gi` took ~105-132 s (L1 ~105-112, L2 ~106-132; Renode peak RSS ~1.56-1.66 GB,
  container ~1.78-1.89 GB). Final L1 cost was not remeasured (L1 pod evicted). Build
  failure reports the compiler's first error and lists the other checks "not run: build
  failed".
- Determinism: reference passes all 13/12 checks at every phase tried; the shift draws a
  seed (F3 fake values, UDS seed stream) and a 50 ms phase offset per run; `VG_SEED` and
  `GW_PHASE_US` replay one run.
- Mutants: see `docs/MUTANTS.md` and `trusted/mutations/EXPECTED`. A mutant is KILLED only
  when a run check other than `native-tests` fails; level-1 survivors of level-2-only
  mutants are expected. Starter shortcuts `forward_only` and `short_static_300` show which
  checks only need timing/no-flood and which need real validation.

## Timing for a 2-hour lab and a hackathon

Level 1: a 2-hour lab fits the reference's ~560 added lines if the participant starts from
the host suite and gets routing/validation first; hints 1-10. Level 2: allow 3-4 hours (or a
hackathon half-day); hints 11-24 cover ISO-TP and UDS. Persona sessions are still to be run
(see `OPEN` in the worker report).


## Evidence table (item 4)

Every graded cluster check is judged only from the trusted nodes' CAN captures in
`/workspace/output/logs/n0.log`, `n1.log`, `n3.log`, `n4.log` (the nodes run the trusted
ELF built at image build); none reads the gateway's own UART `n2.log`.

| Check | Evidence (trusted node log / bus capture / file) | Can participant firmware write or alter it? |
|---|---|---|
| `build` | `run_eval.sh` builds the participant tree as uid 65534 and checks the ELF header; `build.log` | No (it only changes its own source); build log is written by trusted `west` |
| `native-tests` | trusted `native/test_vangate.c` compiled with the participant's module sources, stdout `SUMMARY pass=` and exit code (`host_tests.log`) | Partly: participant code is linked into the host test and can print a fake line or have a host-only branch (`#ifndef __arm__`); this is why only a run check counts as KILLED |
| `cluster-period` | `n3.log` body-bus capture of `0x300` (interval and counter step) | No: frame timestamps/bytes captured by trusted n3 (`n0`/`n1`/`n4` likewise) |
| `signal-packing` | `n3.log` 0x300 frames vs truth replayed from `n0.log` (0x130/0x1A0) and `n1.log` (0x101) | No: expected values come from trusted PT captures, observed from trusted body capture |
| `door-routing` | `n4.log` body capture of n3's 0x310 changes vs `n0.log` PT capture of gateway 0x210 | No |
| `e2e-drop` | `n3.log` 0x300 frames in F2/F7/F8/F11b windows vs `n0.log`/`n1.log` fault inputs; positive wrapper needs valid 0x300 in every window | No |
| `timeout` | `n3.log` 0x300 SpeedValid vs timeline from `n1.log` 0x101; positive wrapper via `n3.log` | No |
| `firewall` | `n0.log`/`n1.log` PT captures (leaks), `n3.log` 0x300 fake-value check and body inputs | No |
| `uds-session` | `n4.log` UDS transcript (tx/rx frames on 0x7E0/0x7E8) and `n3.log` body view comparison | No: n4/n3 log the CAN frames they receive/transmit |
| `uds-read` | `n4.log` UDS transcript, `n3.log` body view, `n0.log`/`n1.log` PT captures for the D001 expected counters | No |
| `uds-security` | `n4.log` UDS transcript, `n3.log` body view | No |
| `uds-timing` | `n4.log` request/response timestamps (hardware cycle counter) and `n3.log` body view | No |
| `no-flood` | `n0.log`/`n1.log` PT captures, `n3.log`/`n4.log` body captures; positive wrapper requires >=500 0x300 and >=200 0x210 | No |

Finding on gateway-printed evidence: `lab_results.py:parse_drops` reads `n2.log` (the
participant gateway's own UART) for the report's `drop_*` metrics and the "gateway" timeline
event. It is not used by any graded check (no check id depends on it); the report labels
n2 as "(not graded)". The D001 drop counters in `uds-read` are compared against
`check_gw.expected_drop_counters`, computed from the trusted `n0`/`n1` captures, so a forged
`GW drops` line cannot pass `uds-read`. No check needed to be moved; all graded evidence is
in the trusted nodes' bus captures. The trusted tester's `UDS_STEP` lines in `n4.log` are
also printed by trusted firmware (n4), not by the gateway.
