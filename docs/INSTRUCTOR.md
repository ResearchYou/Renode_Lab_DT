# PressGuard instructor notes

## What the scenario teaches

The participant writes the firmware for one of two safety channels of a hydraulic press. The channels run the same ELF on two Renode boards and each drives its own down valve, so the work teaches a 1oo2 safety architecture and cross-monitoring between independent channels.

The other topics are the ones a safety controller needs in practice:

- Safety telegrams over an untrusted serial link: transport framing with CRC-16, a safety PDU with an implicit connection id in CRC-32, consecutive sequence numbers, a 30 ms watchdog, passivation after any error, and reintegration on the falling edge of `RESET` after two valid telegrams.
- Dual-channel inputs: equivalent pairs (ESTOP, OSSD) and antivalent pairs (two-hand NO/NC), 50 ms discrepancy timers, latched faults, and an immediate stop when either channel of a safety pair opens.
- Two-hand control type IIIC: the 500 ms simultaneity window, stopping before the mute zone when a button is released, and anti-tie-down.
- The stroke state machine with closing, muting below the 6 mm gap, the 200 ms dwell at BDC, return to TDC, stop category 0, reset on the falling edge, and return-to-TDC before a restart after an abort.
- Valve feedback monitoring within 30 ms of the valve command, and cross-monitoring of the partner's valve decision and heartbeat over the 4 ms XSTATE link.
- A real-time budget: the 4 ms scan and the controller share must stay under 20 ms from an INPUT showing the curtain opened to an OUTPUT with `VALVE_DOWN` off, because the safety distance gives the whole chain 125 ms.
- Diagnostics: reporting the classified last communication error, error count and stroke count to the non-safety HMI every 100 ms without letting HMI commands cause motion or muting.

## Levels (ps-11)

- **Level 1 (course lab, `PG_LEVEL=1`)**: the five modules `pg_codec.c`, `supervision.c`,
  `inputs.c`, `stroke.c` and `scan.c` are given complete; the participant writes `twohand.c`,
  `valvemon.c` and `crossmon.c` (about 220 changed lines). The level-1 native suite compiles
  only those three modules (+ the given `pg_codec.c` helpers they link) and has 29 checks.
  All 15 checks are graded; the level-1 starter passes nine of 15 (the nine no-regression checks listed
  in `scenario.yaml` `baseline.1`). The statement is `ide/problem/problem-l1.md`.
- **Level 2 (`PG_LEVEL=2`)**: the full task, all eight modules, 148-check native suite,
  baseline `[mute-and-return, estop-reset]`.
- The level is baked into each image (`ENV PG_LEVEL`, `LEVEL.md`, `problem_seed/problem.md`);
  `PG_LEVEL=1` and `PG_LEVEL=2` images are built from the same tree.

## Expected order of work and time

The scenario is designed for a 2-hour lab at level 1 and a longer hackathon session at level 2. The expert estimate is 90 minutes, intermediate 150 minutes and novice 210 minutes (`scenario.yaml`). The intermediate allocation per TODO is:

| TODO | File | Topic | Time |
|---|---|---|---:|
| 1 | `firmware/src/pg_codec.c` | CRC-16, CRC-32 with connection id, frames, PDUs, classification | 20 min |
| 2 | `firmware/src/supervision.c` | Receiver, watchdog, passivation, reset-edge reintegration | 15 min |
| 3 | `firmware/src/inputs.c` | Equivalent and antivalent pairs, discrepancy, latched clearing | 20 min |
| 4 | `firmware/src/twohand.c` | 500 ms window, hold, anti-tie-down | 15 min |
| 5 | `firmware/src/stroke.c` | States 0-8, cycle, aborts, E-stop, faults and lamps | 30 min |
| 6 | `firmware/src/valvemon.c` | Valve feedback 30 ms monitor and reset condition | 10 min |
| 7 | `firmware/src/crossmon.c` | 4 ms XSTATE, partner comparison, silence, reset | 15 min |
| 8 | `firmware/src/scan.c` | Wiring, slots, OUTPUT/XSTATE/STATUS, error and stroke counters | 25 min |

The normal order is TODO 1, 2, 3, 4, 5, then 8 to reach the first moving ram, then 6 and 7 and the rest of 8. The ram cannot move until TODOs 1, 2, 3, 4, 5 and 8 exist. Running the sample suite after each module is the quick loop (seconds); the full run takes 4 to 6 minutes because it emulates five boards for three segments.

## Three mistakes to expect most

1. **CRC or PDU layout shortcuts.** Hashing only the payload without the connection id, getting the CRC byte order wrong, or inventing a CRC field in the 8-byte STATUS PDU. The graded `native-suite` catches this first; `comm-classify` catches a wrong connection id or error class in the full run.
2. **Reset and passivation handling.** Reintegrating on a rising edge, clearing a fault without the open-then-closed input sequence, or allowing the valve to run before two valid telegrams in a row. Expect failures in `comm-detect`, `comm-classify` and `estop-reset`, and in `input-discrepancy` for input fault clearing.
3. **Two-hand and muting edge cases.** Treating the antivalent pair as "NO and NC must always differ" (so a released pair with both contacts open faults), stopping on a hand release after the mute zone has been reached, or allowing a new start below TDC without first returning to TDC. These show in `two-hand`, `mute-and-return` and `curtain-stop`, and often in `production` if the machine stops without a planned cause.

## Known limits

- The graded native suite compiles and runs the participant's module code in its own process. The headers are replaced with trusted copies and the summary line is bound to a nonce, but a determined participant can still read data from the suite process. It is a gate for honest mistakes, not a hostile-code sandbox.
- ps-09/ps-10: the segments run at most 36 virtual seconds (P), 30 s (N) and 20 s (E), with V1 drawn in 25.5-26.5 s; plan boundary draws are recorded in `plan.jsonl` and printed in the check details. Each run draws a seed from `/dev/urandom` when `PG_SEED` is unset, prints `PG_SEED=<n>` in the first run-log line and the report header, and accepts `PG_SEED=<n>` to replay the same plan. A firmware that only fails a boundary probe still fails a run check, not only `native-suite`.
- ps-09: `pg_crc32`'s final XOR is not used by the segment wire path (the protocol uses `pg_crc32_conn`), so the `pg_crc32` final-XOR mutant is NATIVE-ONLY; the native suite is its only evidence. F7 on `IO->A` is a no-op (destination is already A); on `A->IO`/`B->IO` it drops the OUTPUT frame and shows as a plant `sequence` error. Valve feedback timing is observed through the normal 17 ms spool-close disagreement and V1; no extra short glitch is injected.
- ps-09: `D1`/`D2` force OSSD_1 off for the drawn pulse; `D2` leaves the latched OSSD fault in place at the end of P, so later P checks run with the channels in IDLE plus a stale input fault bit (checks that need a finished stroke use the earlier part of P).
- Both channels run the same ELF and are told apart only by the role word at `0x080FC000`. A bug that affects both channels identically shows up as a common-mode failure; the only role-specific difference is B's `VALVE_UP` being ignored.
- Only the trusted node logs (n2 plant, n3 injector, n4 HMI) are graded. The channel console output is not evidence, and a change to the participant's `firmware/tests/` does not affect the hidden graded suite.
- Some plan events can be skipped by the trusted operator in a given seed with a reason (for example O3, O4 or O8 in seed 1); the checks follow those skip lines. Fault times, positions and attacked connections vary with the seed, so a firmware that special-cases one seed will fail another.

## Worked example in the statement

The INPUT telegram in the statement's worked example was produced from the trusted Python model. Run this from the repository root to regenerate it after a protocol change:

```
python3 -c 'import sys; sys.path.insert(0,"trusted/common"); import pg_ref as p; pdu=p.input_pack({"seq":1,"inputs":0x2A5F,"io_status":1}, p.PG_CONN_IO_A); print(pdu.hex(" ")); print(p.pg_frame_build(p.PG_ADDR_A,p.PG_ADDR_IO,p.PG_TYPE_INPUT,pdu).hex(" "))'
```
