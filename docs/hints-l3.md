# Hint ladder: VanGate, level 3

Converted from `docs/hints.md` (the same texts, one heading per hint, numbered again).

## Hint 1: Start with `host_tests.log`

Run `bash /workspace/scripts/entrypoint.sh`. The shift runs only when the
   build and `native-tests` are green, so the first log to read is `host_tests.log`: one line per call of your
   functions, with what came back and what the rules give. The cases `e2e-…` come first and need only
   `gw_e2e_validate`.

## Hint 2: Validation order (R1)

In `gw_e2e_validate` check DLC first, then the CRC with
   `vg_e2e_crc8(data_id, data)` (byte 7), then the 4-bit counter from byte 0 bits 3..0.
   `d = (counter - ref) & 0x0F`; accept 1 and 2; count each discard in `drop_dlc`,
   `drop_crc`, `drop_counter`; after a jump `d > 2` move the reference to the received
   counter, after a repeat (`d == 0`) keep it. `ref_valid` must become true on the first
   good frame and `gw_e2e_reset` only clears the reference, not the drop counters.

## Hint 3: Rounding and signed values (R2)

`gw_disp_speed_raw` converts `0.01 km/h` to
   `0.1 km/h`: `(veh + 5) / 10`, clipped 4095. `gw_soc_pct` converts `0.5 %` to `1 %`:
   `(soc_x2 + 1) / 2`, clipped 127. `BattLow` must use the unrounded `soc_x2 < 20`, not the
   rounded percent. `PackPower` multiplies the **signed** `packi_x10` by `packv_x10`
   (raw product in 0.01 W; the result is in the codec header's unit, 1 kW, as
   `vg_300_t.pack_power_kw` says), rounds halves away from zero and saturates -127..127.

## Hint 4: Timeout and recovery (R3)

`gw_cluster_tick` is timed out when `has_101` is false or
   `now_us - last_101_us > 30000` (strictly older than 30 ms; exactly 30 ms is still
   valid). On a timeout set `speed_valid = false` and `good_after_timeout = 0`. In
   `gw_cluster_on_101`, count two good frames before setting valid; `gw_cluster_on_101_invalid`
   resets only that pending count. Remember `main.c` must call `gw_e2e_reset(&e2e_101)` when
   the timeout fires.

## Hint 5: Build `0x300` from the latest accepted frames

`gw_cluster_build` calls `tick`,
   clears `out`, then fills speed (0 with `SpeedValid = 0`), SoC, flags and PackPower; the
   caller sets the counter and packs with `vg_pack_300`. `gw_cluster_on_130` and
   Before any accepted `0x1A0`, `SoC` is 0, `BattLow` is 1 (0 % is below 10.0 %) and
   `PackPower` is 0; before any accepted `0x130`, `BrakeWarn` is 0; before any accepted
   `0x101`, `SpeedValid` and `DispSpeed` are 0. `gw_cluster_on_130` and
   `gw_cluster_on_1a0` store the latest accepted fields; they do not time out.

## Hint 6: Door frame (R4) and the 20 ms bound

In `gw_doors_set`, mask the door bits and return
   true only on a change. In `gw_doors_next_frame`, increment the 4-bit counter and call
   `vg_pack_210`. On `0x310` in `on_body`, unpack it, update the state and send a `0x210`
   immediately on a change; also send the periodic one every 100 ms from `main`.

## Hint 7: CAN callbacks and queues

`vg_can_start(on_pt, on_body, NULL)` already gives you the
   two callbacks with the two-FIFO setup. `handle_pt_frame` must switch on `0x101`, `0x110`,
   `0x130`, `0x1A0`, validate each with its own `gw_e2e_t` state and its own data id, and
   update `cluster` only on `GW_E2E_OK`. Do the timer scheduling with absolute deadlines
   (`wait_until`) and sleep; do not busy-wait.

## Hint 8: Firewall and sending

In `on_body` ignore every id except `0x310` and `0x7E0`. Send
   `0x210` only on `can_pt` and `0x300` only on `can_body`; retry `can_send` on a full
   mailbox instead of dropping. Do not echo `0x310` and do not forward body frames.

## Hint 9: Diagnostics of level 1

`main.c` and the single-frame part of `gw_isotp.c` are given; `gw_uds_handle` returns the
   response without framing. Fill the TODOs marked `diagnostics`: `10 03` is answered with `50 03` and stored,
   `22 F1 95` with `62 F1 95 56 47 30 33`, an unknown identifier with `7F 22 31`.

## Hint 10: Read the failures before changing more

Check `native-tests` first (exact branch),
    then `signal-packing`, `timeout`, `e2e-drop` and `door-routing` details in the report.
    A failure line names the time, the frame and the accepted value list; compare it with
    the trusted logs under `logs/`. Do not weaken the rules.

## Hint 11: Sending several frames

In `gw_isotp.c`: a first frame carries the 12-bit length and 6 bytes and then waits; consecutive
   frames count 1, 2, ... 15, 0, 1. After the number of frames that the flow control allowed, wait again. Flow control
   with status 1 changes nothing, with status 2 it ends the transfer.

## Hint 12: When does S3 end?

(level 3) `gw_uds_tick` sees the time of the last request, so the check belongs there, before the new
   request is handled: more than 5 s, not 5 s or more. On expiry the session becomes default and the seed is
   forgotten; `unlocked` and the wrong-key count stay as they were. Separately, `gw_uds_tick` ends the 2 s
   lockout when `now_us >= delay_end_us`, then sets the count of wrong keys to 0.
## Hint 13: The drop counters

(level 2) `main.c` hands you the 12 counters in the order of the response. The tester reads them twice, the second
   time near the end. If one is off by a few, look at which cause you count a frame under (DLC before CRC before counter)
   and whether a timeout resets a counter: it must only reset the reference.

## Hint 14: Security access

(level 3) Step the xorshift32 state once per `27 01` and answer with the new state. Forget the seed after every
   key, right or wrong. The third wrong key gets `36` instead of `35` and starts the lockout. In `0x27` check
   the length (`13`) before the subfunction (`12`), and for a valid-length `01` or `02` check the lockout (`37`)
   before the seed check, so `27 02` without a seed during the lockout gets `37`, not `22`.
## Hint 15: Write `0x2E D010`

(level 3) A request shorter than 3 bytes gets `7F 2E 13` first, then check the session
    (`7F 2E 7F` in default), then lock (`7F 2E 33`), then DID (`7F 2E 31`), then length 5 (`7F 2E 13`);
    success is `6E D0 10`.
## Hint 16: Flow control in `main.c`

(level 2) Flow-control frames arrive on `0x7E0` and are already queued in `diag_fc_q`. After each frame you
   sent, ask `vg_isotp_tx_waiting_fc`: wait for the queue if it says so, otherwise sleep for STmin before the next frame.

## Hint 17: 50 ms to the first response

`uds-timing` measures from the request to the first response frame. Send the
    first frame of a long answer at once; only the consecutive frames wait for flow control.
