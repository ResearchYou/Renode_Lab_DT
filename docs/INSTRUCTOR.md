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
| 1 | Two-hand control and the two monitors | `twohand.c`, `valvemon.c`, `crossmon.c` | 154 | 31 checks, these three modules | `boot-ready`, `hmi-no-motion`, `comm-classify`, `run-completes` |
| 2 | The black channel: safety CRC, connection id, sequence, watchdog, passivation | `supervision.c`, nine functions of `pg_codec.c` | 142 | 167 checks, all modules | `hmi-no-motion`, `run-completes` |
| 3 | Safety inputs, and one scan that ties the modules together | `inputs.c`, `pg_scan()` | 199 | 167 | `hmi-no-motion`, `run-completes` |
| 4 | The stroke state machine | `pg_stroke_step()` | 166 | 167 | `hmi-no-motion`, `run-completes` |

- All 17 checks are graded at every level; the 16 checks of the press, and `run-completes`, which every starter passes. `hmi-no-motion` is a prohibition: it says "HMI commands move nothing", and a press that never moves obeys it.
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

At levels 2, 3 and 4 the press does not move until the open modules work; at level 1 it moves as soon as `twohand.c` does. Running the sample suite after each module is the quick loop (seconds); the full run takes 7 to 10 minutes because it emulates five boards for three segments.

## Three mistakes to expect most

1. **CRC or PDU layout shortcuts.** Hashing only the payload without the connection id, getting the CRC byte order wrong, or inventing a CRC field in the 8-byte STATUS PDU. The graded `native-suite` catches this first; `comm-classify` catches a wrong connection id or error class in the full run.
2. **Reset and passivation handling.** Reintegrating on a rising edge, clearing a fault without the open-then-closed input sequence, or allowing the valve to run before two valid telegrams in a row. Expect failures in `comm-detect`, `comm-classify` and `estop-reset`, and in `input-discrepancy` for input fault clearing.
3. **Two-hand and muting edge cases.** Treating the antivalent pair as "NO and NC must always differ" (so a released pair with both contacts open faults), stopping on a hand release after the mute zone has been reached, or allowing a new start below TDC without first returning to TDC. These show in `two-hand`, `mute-and-return` and `curtain-stop`, and often in `production` if the machine stops without a planned cause.

## The order of a run

`docker/scripts/entrypoint.sh` treats the participant's files as code of a stranger:

1. `trusted/tools/participant.py` records the trusted files, then builds the channel firmware (`west`) from the participant's `src/` and `include/` with the grader's own `main.c`, build files and headers and the participant's half of the host suite as user 61234 in labkit's sandbox: no network, no read access to `/workspace/trusted`, no write access outside its scratch directory.
2. The suite's checks run in a process of their own (user nobody). They call the interface functions through a pipe (`trusted/native/rpc.h`; the two ends are generated by `gen_rpc.py`), and the participant's process only returns values. A crash, a hang over 5 s, an answer to another call or a malformed value fails that check and every later one.
3. Everything of user 61234 is killed and checked dead, and the trusted files are compared. A difference is the failed check `trusted-inputs`.
4. The channel ELF answers the host suite's calls once more on one emulated board that has booted it as in the run (`trusted/native/board.py`, [TARGET_SUITE.md](TARGET_SUITE.md)). A different answer, a call into the kernel or an access to a hardware register fails `native-suite`.
5. A red build or a red host suite ends the run here with exit code 1; the other checks are "not run". `PG_KEEP_GOING=1` in the environment of the run emulates anyway; the mutation runs need it.
6. Only now the seed is drawn, the plan written and Renode started. Each segment has a processor budget; how it ended is judged before any check (`docs/VALIDATOR.md`, "How a run ends").

A failure of any of these guarantees voids the run (exit code 3). The image contains neither the reference nor the mutation patches nor the attack trees (`.dockerignore`).

What stays possible: code that tells the unit board from the run by the kernel's RAM, by the address of its state or by counting calls (three trees in `redteam/README.md` do it on ps17; the crosslink rule that they break is judged in the run since ps18, `crosslink-reject`), recognising the suite's fixed inputs, and a fault in Renode or the kernel.

## Repeatable

Every script with more than one machine sets serial execution (`labkit.resc` writes the line). The proof is a pair of
equal reference rows in one `lab batch` with `--full-output` and this `--cmd`, which keeps the exit code:

    /workspace/scripts/entrypoint.sh; rc=$?; mkdir -p /workspace/output/nodes; for f in /tmp/pg/[PNE]/dump/n[234].log; do s=${f#/tmp/pg/}; cp $f /workspace/output/nodes/${s%%/*}-${f##*/}; done; exit $rc

`evidence_files` in `scenario.yaml` names the copies. n0 and n1 are the participant's consoles and are left out.

## Who writes the evidence

"Report" means a line the participant's firmware decides: a STATUS telegram, which the panel n4 only prints, or the lamp bit of its OUTPUT. The valve commands and the ram are recorded by the plant n2 and cannot be claimed, only caused. n0's and n1's consoles are never read.

| Check | Evidence | Writer | Can the participant write it? |
|---|---|---|---|
| `native-suite` | `native_suite.log` | the suite's own process, user nobody; `board.py` | no; the participant's code only returns values. On the unit board it shares the memory with `board.c`, but no expected value is there |
| `boot-ready` | STATUS state 1 in P and N | report | **yes, all of it**: reporting IDLE at once passes. `production` proves the readiness, because its first stroke starts at 2.0 s |
| `production` | `PLANT`, `stroke_done`, `EVT` | n2 | no |
| `curtain-stop` | `PLANT`, `hand_at_hazard` | n2 | no |
| `curtain-share` | `tx_input`, `valve_cmd` | n2 | no |
| `mute-and-return` | `PLANT`, `curtain_break` | n2 | no |
| `two-hand` | `two_hand`, `valve_cmd` | n2 | no |
| `estop-reset` | `valve_cmd`, `locked_start`, `reset`; STATUS while the reset is held | n2; report | in part: the "not IDLE while reset is held" sentence. The start tried in that second (`locked_start`) must move nothing, and that is n2's |
| `hmi-no-motion` | `PG_HMI` commands, `valve_cmd`, `PLANT`; STATUS state 3 | n4, n2; report | in part: a firmware that mutes without saying MUTED escapes that sentence, not the motion part |
| `comm-detect` | `PG_INJ`; `valve_cmd`; `IO .. error=` | n3, n2 | no. On an OUTPUT connection it shows the trusted IO block and not the participant's work |
| `comm-classify` | `PG_INJ`, `IO .. error=`; STATUS class, count, fault bit | n3, n2; report | in part: the INPUT side. The report is the requirement here, and it is compared with the injector's log at drawn times |
| `comm-benign` | `PG_INJ`, `IO .. error=`, `valve_cmd`; STATUS | n3, n2; report | in part: hiding a false error in STATUS passes, a needless stop does not |
| `input-discrepancy` | `stuck`, `valve_cmd`, `locked_start`; STATUS for D1 and D2 | n2; report | in part: whether D1 latched. D2 and R1 are backed by the start after R1, which must move nothing |
| `valve-monitor` | `valve_state`, `valve_cmd`; LAMP_LOCKOUT, STATUS state 7 | n2; report | in part: a fault claimed without a look at the switch passes on half of the seeds (`redteam/timeline.patch`); the start after V1 must move nothing |
| `channel-loss` | `valve_cmd`, IO watchdog; STATUS for C1 | n2; report | in part: C1's "no fault" sentence |
| `crosslink-reject` | `PG_XINJ`; `valve_cmd`; STATUS state, fault bits, `err`, `count` | n3, n2; report | in part: the STATUS part. Taking a bad telegram stops the valves, and n2 records that |
| `run-completes` | `renode.json`; the time stamps of n2, n3 and n4 | labkit.resc; n2, n3, n4 | no. Firmware can end the run early, and that fails this check |

Nine of the 16 checks of the press contain a report, one (`boot-ready`) nothing else. What would remove the rest:

- D1: a two-hand start after D1 that must move the ram. P has no free second for it; it needs P at 38 s.
- V1: grading on three seeds; the seed decides which of two strokes loses its valve.

## Limits and margins

"Used" is the largest value of the reference: 96 simulated runs (24 seeds, 4 boot phases; the number of events in brackets) and, where a second value is given, the 20 references of ps11 in Renode (10 seeds, older plan). Margin = (limit - used) / limit.

| Limit | From | Used | Margin | Note |
|---|---|---:|---:|---|
| Ram at rest 125 ms after the break | "T = 125 ms", safety distance | rest 26 ms early (96); 46 ms early | 50 % | of the 52 ms the controller can influence: 73 ms are the curtain and the ram |
| Controller share under 20 ms | statement, "Reaction time" | 10 ms (192) | 50 % | |
| Contact to valves off 28 ms (O7, O8, E1, E3) | next INPUT 8 + share 20 | 19 ms (384) | 32 % | |
| Bad telegram to valve off 20 ms | share | 11 ms (284); 9 ms | 45 % | |
| Lost telegram to valve off 28 ms | seen 8 ms later + share | 19 ms (100); 17 ms | 32 % | |
| Last valid telegram sent to valve off 58 ms | way 4 + watchdog 30 + scan 4 + slot 8 + way 4 + slot 8 | 37 ms (96); 41 ms | 36 %; 29 % | was 54 ms and left out the INPUT's own way, although the time counts from its sending |
| Partner's valve off to own valve off 49 ms | next state 4 + cross-monitor 20 + scan 4 + slot 8 + way 4 + slot 8 | 34 ms (432); 32 ms | 31 % | was 45 ms and left out the 4 ms period of the state; a limit of 40 ms (reference 20) ends 40 to 54 ms after the partner and is outside on some draws only; `clim50` is outside on every draw, and the exact edge is the host suite's (`clim30`) |
| B halted to A's valve off 45 ms | the same without the next state | 33 ms (96) | 27 % | |
| Valve lockout 54 ms | monitor 30 + 4 + 8 + 4 + slot 8 | 40 ms (96); 40 ms | 26 % | was 45 ms, a distance from the reference |
| Dwell 200 +/- 48 ms | "200 ms at BDC", 12 scans | 200 to 230 ms (288); 210 to 230 ms | 38 % | the plant's log has a 10 ms grid |
| Bad crosslink telegram: no valve-off until 100 ms after the last | statement, "only ignored"; 100 ms is five times the 20 ms conflict limit | nearest valve-off 192 ms after the last bad telegram, 327 ms in Renode (`ps18-first-l2`, seeds 3 and 14); at least 25 bad telegrams in a probe (limit 10). `margins.json`: level 2, seeds 1-40 at four boot phases on the host stand-in | 92 %; 150 % | the probe takes only a stroke that no F fault can end early |
| IDLE by 2.0 s | statement | 0.105 s (384) | 95 % | |
| 3 strokes in P | statement | 7 (96) | | |
| Panel quiet time 60 and 150 ms | none: long enough for a reaction (28 ms) and a ram start | 0 events | | failed seed 14 until the panel's times were moved off the strokes |

The values offered nearest to each limit are 440 to 480 and 520 to 580 ms (two hands, 500), 32 to 43 and 58 to 74 ms (discrepancy, 50), gaps of 22 to 26 and 36 to 38 ms (watchdog, 30) and a 14 ms shift (cross-monitor, 20). They cannot come closer: the 8 ms telegram and the 4 ms scan move an edge by up to 12 ms. The exact edges are the host suite's.

Checks that hang on one event of a run: `curtain-stop` and `curtain-share` (one O2), `valve-monitor` (one V1), `channel-loss` X1 (one), O7, O8, O9, A1, D1, D2, R1 (one each). Fixed in time in every run: D1 (33.4 s), D2 (34.1 s) and R1 (34.8 s). V1 falls into one of two strokes.

## Ceiling

No persona has tried levels 2, 3 and 4 in this form, and the six sessions of round 1 worked on all eight modules at once, so there is no measurement of a ceiling. By size each level is one session: 142 to 199 typed lines. If level 4 turns out to be easy, the next level is the channel's `main.c` (telegram reception, scan task, slots) with the stimulus of level 4; that file is given complete today.

## Known limits

- Code that recognises the unit board (by kernel RAM at a fixed address or by counting its calls; the clock and the hardware registers are closed) can still answer it well and behave otherwise in the run. Rules without a run check (the transport CRC, exact edges, a valve that does not open, an emergency stop outside CLOSING) are open to that. `main.c` is the grader's own copy.
- `crosslink-reject` sends a bad telegram together with a good one, in a drawn order, so arrival time does not say which is which. Firmware that chooses between the two by content, for instance the one that agrees with its own valve decision, would pass it in the run; the unit board is what stands against that (`SCENARIO.md`, "Crosslink probes").
- `pg_crc32`'s final XOR is on no telegram's path (they use `pg_crc32_conn`); only the host suite sees it.
- F7 is always on `IO->B`: there a wrong address reaches the other channel. An event that the operator had to skip fails its check, because then the rule was not shown.
- Both channels run the same ELF and are told apart by the role word at `0x080FC000`. A fault in both channels alike is not detected by the pair, as in a real 1oo2 system without diverse software.
- A run draws its seed and prints `PG_SEED=<n>` in the log and the report; the same value replays the plan. The segments take 36, 34 and 20 virtual seconds.
- The report gives `expected`, `actual` and the time of the first wrong value. It draws no time windows: the three segments each start at 0 s and the report has one time axis.
- The run's end is judged by the plant's 10 ms log reaching the end of each segment (void if not); labkit's `run-completes` (1.5.0) is not used.

## Worked example in the statement

The INPUT telegram in the statement's worked example was produced from the trusted Python model. Run this from the repository root to regenerate it after a protocol change:

```
python3 -c 'import sys; sys.path.insert(0,"trusted/common"); import pg_ref as p; pdu=p.input_pack({"seq":1,"inputs":0x2A5F,"io_status":1}, p.PG_CONN_IO_A); print(pdu.hex(" ")); print(p.pg_frame_build(p.PG_ADDR_A,p.PG_ADDR_IO,p.PG_TYPE_INPUT,pdu).hex(" "))'
```
