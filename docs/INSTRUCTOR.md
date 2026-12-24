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

## Levels

One tree builds four images (`--build-arg PG_LEVEL=1` to `4`). A level's starter is the solution of the level before it with only that level's modules open, so size is counted per level against its own starter. Typed lines are the lines the reference adds to that starter, without comments and blank lines; the limit is 250.

| Level | Lesson | Open | Typed lines | Native suite | Starter passes |
|---|---|---|---:|---|---|
| 1 | Two-hand control and the two monitors | `twohand.c`, `valvemon.c`, `crossmon.c` | 153 | 31 checks, these three modules | `boot-ready`, `hmi-no-motion`, `comm-classify` |
| 2 | The black channel: safety CRC, connection id, sequence, watchdog, passivation | `supervision.c`, nine functions of `pg_codec.c` | 142 | 166 checks, all modules | `hmi-no-motion` |
| 3 | Safety inputs, and one scan that ties the modules together | `inputs.c`, `pg_scan()` | 196 | 166 | `hmi-no-motion` |
| 4 | The stroke state machine | `pg_stroke_step()` | 164 | 166 | `hmi-no-motion` |

- All 15 checks are graded at every level. `hmi-no-motion` is a prohibition: it says "HMI commands move nothing", and a press that never moves obeys it.
- A level's image holds no other level's starter, because the level 4 starter contains the solutions of levels 1 to 3 (`docker/scripts/select_level.sh` deletes them). A participant who finished a level knows its solution anyway.
- The four statements come from one source, `tools/statement/problem.src.md`. Edit that file and run `python3 tools/statement/build.py`.
- `firmware/` has all eight modules open (1,177 changed lines). It is no level any more; it is where the stubs come from and what the `short_*` mutants are built on.
- `trusted/tools/tests/test_levels.py` checks all of this.

## Expected order of work and time

Each level fits a 2-hour lab. `scenario.yaml` has the time per level; these are estimates, no level 2 to 4 session has been timed. The intermediate allocation per TODO is:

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

At levels 2, 3 and 4 the press does not move until the open modules work; at level 1 it moves as soon as `twohand.c` does. Running the sample suite after each module is the quick loop (seconds); the full run takes 4 to 6 minutes because it emulates five boards for three segments.

## Three mistakes to expect most

1. **CRC or PDU layout shortcuts.** Hashing only the payload without the connection id, getting the CRC byte order wrong, or inventing a CRC field in the 8-byte STATUS PDU. The graded `native-suite` catches this first; `comm-classify` catches a wrong connection id or error class in the full run.
2. **Reset and passivation handling.** Reintegrating on a rising edge, clearing a fault without the open-then-closed input sequence, or allowing the valve to run before two valid telegrams in a row. Expect failures in `comm-detect`, `comm-classify` and `estop-reset`, and in `input-discrepancy` for input fault clearing.
3. **Two-hand and muting edge cases.** Treating the antivalent pair as "NO and NC must always differ" (so a released pair with both contacts open faults), stopping on a hand release after the mute zone has been reached, or allowing a new start below TDC without first returning to TDC. These show in `two-hand`, `mute-and-return` and `curtain-stop`, and often in `production` if the machine stops without a planned cause.

## The order of a run

`docker/scripts/entrypoint.sh` treats the participant's files as code of a stranger:

1. `trusted/tools/participant.py` records the trusted files, then builds the channel firmware (`west`) and the participant's half of the host suite as user 61234 in labkit's sandbox: no network, no read access to `/workspace/trusted`, no write access outside its scratch directory.
2. The suite's checks run in a process of their own (user nobody). They call the interface functions through a pipe (`trusted/native/rpc.h`; the two ends are generated by `gen_rpc.py`), and the participant's process only returns values. A crash, a hang over 5 s, an answer to another call or a malformed value fails that check and every later one.
3. Everything of user 61234 is killed and checked dead, and the trusted files are compared. A difference is the failed check `trusted-inputs`.
4. A red build or a red host suite ends the run here with exit code 1; the other checks are "not run". `PG_KEEP_GOING=1` in the environment of the run emulates anyway; the mutation runs need it.
5. Only now the seed is drawn, the plan written and Renode started.

A failure of any of these guarantees voids the run (exit code 3). The image contains neither the reference nor the mutation patches nor the attack trees (`.dockerignore`).

What stays possible: code that is right on the host and wrong on the target (`redteam/`), recognising the suite's fixed inputs, and a fault in Renode or the kernel.

## Known limits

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
