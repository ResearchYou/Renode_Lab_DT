# PressGuard reference channel (ps-03b + ps-03d)

The participant-side code of the PressGuard safety channel: header with the datasheet
constants (spec section 3), safety codec, connection supervision, dual-channel inputs,
two-hand control type IIIC, the stroke state machine, valve monitor, cross-monitor and the
4 ms scan that composes them (spec section 6, TODOs 1-8). Pure C11, no Zephyr calls, no
dynamic allocation, time passed in milliseconds. Nothing under `src/`, `include/` or
`tests/Makefile` includes or links anything from `trusted/`; only `tests/test_vectors.py`
compares bytes against `trusted/common/pg_ref.py` (staged beside `reference/` by the goal
check).

## Files

| File | What it does |
|---|---|
| `firmware/include/pressguard.h` | Datasheet constants: frame sync/addresses/types/lengths, the six connection ids, INPUT/OUTPUT bits, states 0-8, error classes, fault bits, timers, CRC parameters, HMI commands. |
| `firmware/src/pg_codec.h/.c` | TODO 1. `pg_crc16` (CCITT-FALSE), `pg_crc32_conn` (IEEE CRC-32 over `conn_id (LE) || data`), `pg_frame_build`/`pg_frame_parse`, PDU `pg_input_build/check`, `pg_output_build/check`, `pg_xstate_build/check`, `pg_status_build/check`, and `pg_classify` (ok / crc / sequence against a sync flag and expected seq). |
| `firmware/src/supervision.h/.c` | TODO 2. `struct pg_sup` receiver per connection: unsynced after boot/error/reset, the next good-CRC telegram syncs, 30 ms `pg_sup_poll_timeout` -> `timeout`, any error passivates (`pg_sup_passivated`), `pg_sup_ok` needs synced + not timed out + 2 valid telegrams, `pg_sup_reset_edge` reintegrates on the falling edge of RESET after 2 valid telegrams (rising edge does nothing), `pg_sup_passivate` for channel faults. |
| `firmware/src/inputs.h/.c` | TODO 3. `struct pg_inputs`: equivalent pairs (ESTOP_1/2, OSSD_1/2) and antivalent pairs (TH_L NO/NC, TH_R NO/NC), 50 ms discrepancy timer (`>` 50 ms faults: 49 ms no, 51 ms yes), latched faults cleared only after both open, both closed, then the reset falling edge; `pg_inputs_stop_now` for "any channel open" stops at once; `pg_inputs_clear`, `pg_inputs_faulted`, `pg_inputs_reset_edge`, `pg_inputs_waiting_reset` (ps-03d: pair ready for the reset edge). |
| `firmware/src/twohand.h/.c` | TODO 4. `struct pg_twohand`: type IIIC, both buttons within 500 ms (499 ms starts, 501 ms does not), `pg_twohand_held` stays true only while both are held, `pg_twohand_stop` on release/abort, `need_release` anti-tie-down (no restart until both released), `pg_twohand_released`. |
| `firmware/src/stroke.h/.c` | TODO 5. `struct pg_stroke` + `pg_stroke_init`, `pg_stroke_step(in, now, out)`: states 0-8 (`ch_status`), the section 4 cycle (two-hand start at TDC -> CLOSING -> MUTED at g <= 6 with MUTE_ZONE on and TDC/BDC consistent -> DWELL 200 ms -> RETURN to TDC), curtain break stops in CLOSING and is ignored in MUTED/RETURN, release of a button in CLOSING stops (O7), e-stop = stop category 0 to STOPPED, abort on a stop, a new two-hand start after a stop first returns to TDC, fault latches LOCKOUT/SAFE cleared only on the reset falling edge. `want_down` is the one-bit valve decision both channels compare in XSTATE; `valve_up` is on channel A only. |
| `firmware/src/valvemon.h/.c` | TODO 6. `struct pg_valvemon`, `pg_valvemon_update(cmd, closed, now)` -> fault latched when `VALVE_x_CLOSED` disagrees with the command for more than 30 ms on either direction (29 ms no fault, 31 ms LOCKOUT), `pg_valvemon_reset_edge`. |
| `firmware/src/crossmon.h/.c` | TODO 7. `struct pg_crossmon`, `pg_crossmon_build` (XSTATE PDU with the right connection id and per-frame seq), `pg_crossmon_rx` (checked with the partner id and next seq), `pg_crossmon_compare` (the partner's VALVE_DOWN decision versus ours: conflict > 20 ms latches, 19 ms does not; no valid XSTATE for > 20 ms latches at 21 ms, 19 ms does not), `pg_crossmon_fault`, `pg_crossmon_partner_lost`, `pg_crossmon_reset_edge`. |
| `firmware/src/scan.h/.c` | TODO 8. `struct pg_scan`, `pg_scan_init(ch_b, now)`, `pg_scan_input(pdu, len, now)` (feeds the INPUT supervisor with this channel's connection id and stores the accepted word), `pg_scan_xstate(pdu, len, now)`, `pg_scan(now, out)`: one 4 ms scan. `out` carries the OUTPUT word, state, faults, last communication error and count, completed strokes, the 4 ms XSTATE PDU, the 8 ms OUTPUT PDU, the 100 ms STATUS PDU and the `send_*` flags. |
| `firmware/tests/test_gate.c` | Native gate part 1: 86 checks over codec vectors, CRC-16/32 check values, frame round-trip, classification, seq wrap, crc/sequence/timeout errors, swapped pair (two sequence errors), reset edge, 49/51 ms discrepancy, 499/501 ms two-hand, tie-down. |
| `firmware/tests/test_gate_ext.c` | Native gate part 2 (ps-03d): a tests-only press model (250/10/300 mm/s, 15/10 ms valve dead times, 2 ms spool switch) and 62 checks over the normal cycle and its state order, O2/O3/O4/O5/O6/O7/O8/H1, valve monitor 29/31 ms both directions, cross-monitor conflict and silence 19/21 ms, 4 ms XSTATE and 100 ms STATUS periods, each error class with its count in the HMI status. |
| `firmware/tests/codec_dump.c` | Prints INPUT/OUTPUT/XSTATE hex for every connection at seq 0, 1, 65535. |
| `firmware/tests/test_vectors.py` | pytest: compares `codec_dump` bytes with `pg_ref.py`'s `input_pack`, `output_pack`, `xstate_pack` (54 cases + 1 CRC check = 55 tests). Skips when `trusted/common` is not staged. |
| `firmware/tests/Makefile` | Host gcc build of `test_gate` (both test files) and `codec_dump` (`-std=c11 -Wall -Wextra -Werror -O2`). |

## Scan order (`pg_scan`)

1. `pg_sup_poll_timeout` (30 ms watchdog on this channel's INPUT connection).
2. `pg_inputs_update` with the last accepted INPUT word; `pg_twohand_update` with the
   two-hand NO bits gated by `pg_inputs.two_hand_ok[0/1]` (a pair in discrepancy does not
   count as pressed).
3. RESET falling edge: `pg_inputs_reset_edge`, `pg_twohand_stop`, `pg_sup_reset_edge`,
   `pg_valvemon_reset_edge`, `pg_crossmon_reset_edge`.
4. `pg_valvemon_update` (command = VALVE_DOWN of the previous scan, switch = this channel's
   `VALVE_x_CLOSED`).
5. `pg_stroke_step` with `permit = pg_sup_ok && !pg_sup_passivated`, `comm_fault =
   pg_sup_passivated`, `valve_fault`, `partner_fault = pg_crossmon_fault`, `inputs_fault`.
6. Build the OUTPUT word (VALVE_DOWN, VALVE_UP, LAMP_LOCKOUT, LAMP_RESET).
7. `pg_crossmon_compare` with this scan's VALVE_DOWN decision.
8. `pg_crossmon_build` on the 4 ms slot (XSTATE), `pg_output_build` on the 8 ms slot
   (OUTPUT, seq++), `pg_status_build` on the 100 ms slot (STATUS: state, faults, last
   communication error, error count, strokes).

## What the Zephyr main (next task) must wire

- UARTs: USART1 = `cellnet` on A, `cellnet_b` on B (INPUT from IO on `PG_CONN_IO_A`/`PG_CONN_IO_B` by channel, OUTPUT
  to `PG_ADDR_IO` from `output_pdu`), USART3 = crosslink (XSTATE to the partner
  `PG_ADDR_B`/`PG_ADDR_A` from `xstate`, receive via `pg_scan_xstate`), USART2 = console;
  HMI STATUS frames to `PG_ADDR_HMI` from `status`. Frames are transport frames
  (`pg_frame_build`/`pg_frame_parse`) around the scan's PDUs.
- Timers: a 4 ms `k_timer` calling `pg_scan`; an 8 ms slot sending OUTPUT when
  `out.send_output`; the 100 ms slot sends STATUS when `out.send_status`. 1 kHz is the
  plant's, not the channel's.
- Role word: read `0x080FC000` once at boot: `0x0000000A` = channel A (`ch_b = false`),
  `0x0000000B` = channel B (`ch_b = true`), anything else keeps the valve off and prints
  `PG_FATAL identity` (section 2).
- HMI commands (type 0x30) are informational only: they do not enter `pg_scan`.

## How to run on the cluster

Stage only `reference/` and `trusted/common/` in a scratch directory outside the worktree
(the repo root holds `.git-credentials`):

```bash
T=/tmp/pg-stage; rm -rf "$T"; mkdir -p "$T/trusted"
cp -r reference "$T/"; cp -r trusted/common "$T/trusted/"
./.lab run --id ps03d-gate-16 --image renode-lab/base:zephyr4.4.1-renode1.16.1 \
  --firmware "$T" --firmware-path /work/repo --cpu 1 --mem 1Gi \
  --cmd 'cp -r /work/repo /tmp/r && cd /tmp/r/reference/firmware/tests && make -s 2>&1 | tail -5; ./test_gate > /tmp/g.out 2>&1; rc=$?; tail -200 /tmp/g.out; echo "gate-rc=$rc"; cd /tmp/r && python3 -m pytest -q -p no:cacheprovider reference/firmware/tests 2>&1 | tail -5'
```

ARM check (the pure C11 library sources `src/*.c` other than `main.c` compile for Cortex-M4):

```bash
./.lab run --id ps03d-arm-1 --image renode-lab/base:zephyr4.4.1-renode1.16.1 \
  --firmware "$T" --firmware-path /work/repo --cpu 1 --mem 1Gi \
  --cmd 'cd /work/repo/reference/firmware/src && for f in *.c; do [ "$f" = main.c ] && continue; arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb -mfloat-abi=hard -mfpu=fpv4-sp-d16 -O2 -Wall -Wextra -Werror -I../include -I. -c "$f" -o /tmp/x.o || echo "ARMFAIL $f"; done; echo arm-done'
```

`main.c` is the Zephyr application entry: it includes `<zephyr/device.h>`, `<zephyr/drivers/uart.h>`, `<zephyr/irq.h>` and `<zephyr/kernel.h>`, so it needs the Zephyr build's generated include paths and is built by the `west build -b stm32f4_disco` of `trusted/tools/run_segments.sh` (and `run_plant.sh`); the bare `arm-none-eabi-gcc` command above covers the eight library sources alongside it.

## Run ids

| Run id | What | Result |
|---|---|---|
| ps03b-gate-1 | first build | compile error (`-Werror=unused-parameter`) |
| ps03b-gate-2 | after fix | 79 PASS / 3 FAIL (CRC id question, OSSD fixture, two-hand 600 ms fixture) |
| ps03b-gate-3 | after fixes | 81 PASS / 2 FAIL (CRC bare value; two-hand 600 ms fixture) |
| ps03b-gate-4, -5, -6 | CRC/600 ms edits | 81 PASS / 2 FAIL (same two; edits not all in the upload) |
| ps03b-gate-7 | after twohand rewrite | 82 PASS / 2 FAIL (CRC expectation still wrong) |
| ps03b-gate-8 | final | 85 PASS / 0 FAIL, `pytest` `55 passed` |
| review rerun (goal0830) | `pg_crc32` added, gate checks 0xCBF43926 directly | 86 PASS / 0 FAIL, `pytest` `55 passed` |
| ps03b-arm-1 | ARM check, final sources | `arm-done`, no ARMFAIL |
| ps03d-gate-1 | part 2 first compile | `-Werror` errors (missing decl, signedness, field names) |
| ps03d-gate-2, -3 | compile fixes | `any_fault` build error, then 86/0 part 1 only (`gate_part2_run` missing) |
| ps03d-gate-4..6 | part 2 build and first run | part 2 executed: 20 FAIL (mute_zone spool check, valve monitor direction, crossmon 19 ms, H1 warm-up, O8 reset) |
| ps03d-gate-7..10 | fixes (mute zone, press model dead times, test warm-up, O5/O6 timing) | 131 PASS / 0 FAIL |
| ps03d-gate-11..14 | O6/O5, valve monitor stuck spool, crossmon silence, extra STATUS/XSTATE checks | 138..147 PASS, one stroke-count FAIL until `return_from_cycle` |
| ps03d-gate-15 | `return_from_cycle` counted on RETURN only from a full cycle | 148 PASS / 0 FAIL, `gate-rc=0` |
| ps03d-gate-16 | goal-check command (tail 3) | 148 PASS / 0 FAIL, `gate-rc=0`, `55 passed` |
| ps03d-gate-17 | final goal-check command after dead test helpers removed | 148 PASS / 0 FAIL, `gate-rc=0`, `55 passed` |
| ps03d-arm-1 | ARM check, all `src/*.c` | `arm-done`, no ARMFAIL |
| ps03d-arm-2 | ARM check after final cleanup | `arm-done`, no ARMFAIL |

## Ambiguities in sections 3-6 and how they were decided

- **CRC-32 check value.** `pg_crc32_conn` folds the connection id ahead of the data, so even
  id 0 gives 0x22896B0A for `"123456789"`; the bare 0xCBF43926 is the CRC with no id bytes
  (matches `pg_ref.py` and `trusted/README.md`). `pg_crc32` is the CRC without the id; the
  gate checks `pg_crc32("123456789") == 0xCBF43926` and `pg_crc32_conn(0, ...) == 0x22896B0A`,
  and pytest cross-checks every connection id against `pg_ref.py`.
- **Swapped pair.** With the resync rule ("the next good-CRC telegram sets the expected seq")
  a swap gives one `sequence` error at the swap and the second one period later on the next
  telegram; the gate drives that 3-telegram sequence to show two `sequence` errors and no
  `crc`.
- **Passivation vs. syncing.** `pg_sup_ok` is false until 2 valid telegrams after any error;
  the reset falling edge does not clear the valid-run requirement, and a rising edge does
  nothing (ISO 13849-1 reset on edge).
- **Two-hand 500 ms boundary.** 499 ms is inside the window, 501 ms is outside (strictly
  `<= 500`); after either release `pg_twohand_stop` sets `need_release` so the next start
  needs both released.
- **Input clearing.** "Both open, both close, then reset" is evaluated per pair for all four
  pairs; a pair whose fault is latched stays latched until its own sequence plus a reset
  falling edge. `stop_now` is purely combinational on the ESTOP and OSSD pairs.
- **Fault bit numbering.** Section 3 does not list XSTATE/STATUS `faults` bits; the header
  defines `PG_FAULT_*` bits (ESTOP, OSSD, TWOHAND, COMM, VALVE, PARTNER); the stroke
  machine reports the active ones (`PARTNER` for cross-monitor, `VALVE` for the valve
  monitor, `COMM` for passivation, `ESTOP`/`OSSD` for input faults, `TWOHAND` unused so
  far).
- **How a fresh cycle starts (section 4 vs section 5 O2).** Section 4 says "two-hand start
  at TDC -> closing". Section 5 adds that after a stop the next start "first returns the ram
  to TDC". Decided: a two-hand start at TDC (with no stop pending) goes straight to
  CLOSING; when the ram is not at TDC, or the channel is in STOPPED, the start goes to
  RETURN (valve up on A) first, RETURN completes at TDC and returns to IDLE with the
  session ended, so the next two-hand start at TDC closes.
- **Should CLEAR be checked before two-hand start?** `pg_twohand_update` and
  `pg_inputs_clear`: the stroke machine starts from `twohand_start` (which already requires
  both buttons held within 500 ms and both released since the last stop); input faults
  keep the machine locked out anyway.
- **Mute zone consistency.** "MUTE_ZONE on and BDC/TDC consistent" is taken as: MUTE_ZONE
  bit on and not (TDC and BDC both on). The spool switch during CLOSING is open (the valve
  is commanded on, VALVE_CLOSED off), so it is not required closed in the mute check.
- **Dwell start.** Dwell is entered from MUTED after 200 ms at the BDC end (`PG_DWELL_MS`),
  and can be entered directly when BDC is on; the 200 ms dwell then delays RETURN.
- **E-stop reset (section 6: "ready only on the falling edge of reset").** E-stop opening
  (not both closed) applies stop category 0 at once and moves to STOPPED (not LOCKOUT).
  After the e-stop is closed again, the channel returns to IDLE on the reset falling edge
  (a reset already held while the e-stop opens does not count: the falling edge is what
  rearms); LAMP_RESET is shown while the e-stop latch is set.
- **Valve monitor window.** "within 30 ms ... otherwise LOCKOUT": the disagreement window
  is measured from the command change (or from the first scan after reset) and faults
  strictly after 30 ms (29 ms no fault, 31 ms LOCKOUT); a fault latches until reset.
  VALVE_x_CLOSED is expected on when the valve is commanded off and off when commanded on.
- **Cross-monitor decision bit.** XSTATE carries `outputs` (the OUTPUT word); the compared
  valve decision is the VALVE_DOWN bit of that word, and XSTATE also carries the accepted
  INPUT word, state and faults. A conflict longer than 20 ms (21 ms) latches SAFE on this
  channel; the 20 ms silence uses the same rule, with no valid frame for more than 20 ms
  (19 ms no fault, 21 ms fault) latches SAFE/LOCKOUT. Both are cleared only by the reset
  falling edge.
- **SAFE vs LOCKOUT.** SAFE (8) is used for communication passivation and cross-monitor
  faults; LOCKOUT (7) for input discrepancy faults and the valve monitor. LAMP_LOCKOUT is
  on in LOCKOUT only.
- **HMI status layout.** Section 3 order: `state u8, faults u16 (LE), last_comm_error u8,
  comm_error_count u16 (LE), strokes u16 (LE)`, 8 bytes, no CRC (STATUS is non-safety).
  `pg_scan` builds it every 100 ms from the supervision's last error and count; the gate
  checks the byte layout and each error class with count 1.