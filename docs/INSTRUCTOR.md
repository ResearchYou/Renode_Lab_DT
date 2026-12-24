# Instructor notes: VanGate (stm32f4-multi/can-body-gateway)

## What the task asks

The participant implements the gateway application for `n2` in `firmware/` (Zephyr 4.4.1,
five STM32F4 Renode machines). The CAN bring-up, DBC header, codec helpers, CRC helper,
seed/key function and UART log helper are given; the headers under `firmware/include/` are
the fixed host-suite interface. The participant fills `gw_e2e.c` (E2E CRC/counter),
`gw_cluster.c` (0x300 fields, rounding, PackPower, 30 ms timeout, two-good-frame recovery),
`gw_doors.c` (0x210), `gw_isotp.c` (level 2 ISO-TP), `gw_uds.c` (level 2 UDS) and the CAN
callback/timer/diagnostic wiring in `main.c`.

Level 1 (course lab): requirements 1-4 plus single-frame UDS `0x10` and `0x22 F195`; 12
checks, tester sends only those two steps. Level 2 (hackathon): everything plus ISO-TP
multi-frame (F190 VIN, D001 drops) and security access/`0x2E`; 13 checks. Both are built
from one tree with `--build-arg VG_LEVEL=1|2`; `LEVEL.md` in `problem_seed` states the
level and installs the matching `problem.md`.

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

Measured on the final images (`vg04-starter-l1`, `vg04-starter-l2` and the matrix starter
rows): the untouched starter passes only `build` (1 point) at both levels; `baseline:
[build]` in `scenario.yaml` and `STARTER_BASELINE` in `trusted/harness/lab_results.py`, so
the report says "n of m checks beyond the starter" (0 of 11 at level 1, 0 of 12 at level 2,
or 1 of 12 at level 2 points-wise as shown by labkit). Every other check fails with
evidence: `native-tests` first failing branch in `gw_e2e.c`; cluster/door/e2e/timeout/
firewall/no-flood lack frames; UDS checks lack responses (and the level-1 tester sends
exactly two requests).

## Grading notes

- Checks are the 13 SPEC section 6 ids at level 2 (12 at level 1, no `uds-security`).
  Weights: 1,1,2,3,2,2,2,3,1,2,3,1,1 = 24 points at level 2; 21 at level 1. labkit reports
  `passed`, `score`, per-check `passed/weight/detail/evidence`, `task` progress against the
  baseline, series of cluster values vs truth and both bus timelines, the seed/phase event
  and the UDS transcript.
- Wall cost on the cluster with `--cpu 2 --mem 3Gi`: reference runs take ~105-132 s total
  (level 1 ~105-112 s, level 2 ~106-132 s; Renode ~20-28 s, Renode peak RSS ~1.56-1.66 GB,
  container peak ~1.78-1.89 GB), well inside the 5-minute budget. Build failure reports the
  compiler's first error and lists the other checks "not run: build failed".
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
