# Hint ladder: VanGate gateway

Level 1 hints (1-10) and level 2 hints (11-18). Each hint names the symptom, file and
concept; none gives a whole function.

## Level 1

1. **Start with the report.** Run `bash /workspace/scripts/entrypoint.sh` and read the
   failed checks and `logs/n2.log`. The starter already has the CAN plumbing, timers and
   diagnostic skeleton, so it sends a constant `0x300` and no `0x210`/UDS answer. The host
   suite (`native-tests`) fails first in `gw_e2e.c`: `test_crc_and_counter` expects
   `gw_e2e_validate` to reject a bad DLC, a bad CRC and a repeated/jumped counter.
2. **Validation order (R1).** In `gw_e2e_validate` check DLC first, then the CRC with
   `vg_e2e_crc8(data_id, data)` (byte 7), then the 4-bit counter from byte 0 bits 3..0.
   `d = (counter - ref) & 0x0F`; accept 1 and 2; count each discard in `drop_dlc`,
   `drop_crc`, `drop_counter`; after a jump `d > 2` move the reference to the received
   counter, after a repeat (`d == 0`) keep it. `ref_valid` must become true on the first
   good frame and `gw_e2e_reset` only clears the reference, not the drop counters.
3. **Rounding and signed values (R2).** `gw_disp_speed_raw` converts `0.01 km/h` to
   `0.1 km/h`: `(veh + 5) / 10`, clipped 4095. `gw_soc_pct` converts `0.5 %` to `1 %`:
   `(soc_x2 + 1) / 2`, clipped 127. `BattLow` must use the unrounded `soc_x2 < 20`, not the
   rounded percent. `PackPower` multiplies the **signed** `packi_x10` by `packv_x10`
   (units 0.01 kW), rounds halves away from zero and saturates -127..127.
4. **Timeout and recovery (R3).** `gw_cluster_tick` is timed out when `has_101` is false or
   `now_us - last_101_us > 30000` (strictly older than 30 ms; exactly 30 ms is still
   valid). On a timeout set `speed_valid = false` and `good_after_timeout = 0`. In
   `gw_cluster_on_101`, count two good frames before setting valid; `gw_cluster_on_101_invalid`
   resets only that pending count. Remember `main.c` must call `gw_e2e_reset(&e2e_101)` when
   the timeout fires.
5. **Build `0x300` from the latest accepted frames.** `gw_cluster_build` calls `tick`,
   clears `out`, then fills speed (0 with `SpeedValid = 0`), SoC, flags and PackPower; the
   caller sets the counter and packs with `vg_pack_300`. `gw_cluster_on_130` and
   `gw_cluster_on_1a0` store the latest accepted fields; they do not time out.
6. **Door frame (R4) and the 20 ms bound.** In `gw_doors_set`, mask the door bits and return
   true only on a change. In `gw_doors_next_frame`, increment the 4-bit counter and call
   `vg_pack_210`. On `0x310` in `on_body`, unpack it, update the state and send a `0x210`
   immediately on a change; also send the periodic one every 100 ms from `main`.
7. **CAN callbacks and queues.** `vg_can_start(on_pt, on_body, NULL)` already gives you the
   two callbacks with the two-FIFO setup. `handle_pt_frame` must switch on `0x101`, `0x110`,
   `0x130`, `0x1A0`, validate each with its own `gw_e2e_t` state and its own data id, and
   update `cluster` only on `GW_E2E_OK`. Do the timer scheduling with absolute deadlines
   (`wait_until`) and sleep; do not busy-wait.
8. **Firewall and sending.** In `on_body` ignore every id except `0x310` and `0x7E0`. Send
   `0x210` only on `can_pt` and `0x300` only on `can_body`; retry `can_send` on a full
   mailbox instead of dropping. Do not echo `0x310` and do not forward body frames.
9. **Single-frame UDS (level 1).** The `main.c` diag path and `gw_isotp.c` single-frame
   skeleton are given; `gw_uds_handle` returns the response payload. Fill the TODO
   decisions: `0x10 03 -> 50 03` (echo the requested subfunction), `0x22 F1 95 ->
   62 F1 95 56 47 30 33`, and an unknown DID (`0x22 12 34`) -> `7F 22 31`; answer within
   50 ms (P2).
10. **Read the failures before changing more.** Check `native-tests` first (exact branch),
    then `signal-packing`, `timeout`, `e2e-drop` and `door-routing` details in the report.
    A failure line names the time, the frame and the accepted value list; compare it with
    the trusted logs under `logs/`. Do not weaken the rules.

## Level 2 (also uses the level-1 hints)

11. **ISO-TP reassembly and segmentation.** Implement `vg_isotp.c`: SF length 1..7; FF
    carries the 12-bit length and 6 bytes and requests FC `30 BS STmin`; CF sequence starts
    at 1 and wraps 15 -> 1; honour the FC block size for further FC requests; return -1 on
    a wrong sequence number and -2 when the buffer is too small. TX emits FF, waits for FC,
    then CFs, honouring the tester's BS = 0 and STmin = 5 ms (`vg_isotp_stmin_us`).
12. **UDS session state (R6).** `0x10` subfunction 01/03, other 12, bad length 13; changing
    session clears unlocked/seed. S3 expiry after 5 s without requests returns extended to
    default and clears seed state. `tick` also clears the 2 s security delay and attempts.
13. **Reads and the drop counters.** `0x22 F190` returns 20 bytes (`62 F190` + 17-byte VIN);
    `F195` returns 7 bytes (`62 F195` + `VG03`); `D001` returns 51 bytes (`62 D001` + 12
    big-endian uint32 drop counters in message order 101,110,130,1A0, each dlc/crc/counter);
    unknown DID 31. The trusted shift compares `D001` against its own count from the bus
    logs, so keep the 12 counters exact and do not reset them on a timeout.
14. **Security access.** On `27 01` draw the next xorshift32 value from `rng` (seeded with
    the run seed from flash `0x080FC004`), return `67 01` + seed big-endian; `67 01` during
    the lockout is NRC `37`. On `27 02` compare the 32-bit big-endian key with
    `gw_seedkey_compute(seed)`. Wrong key -> `35`, third wrong -> `36` and start a 2 s delay;
    right key -> `67 02`, unlocked = true, attempts reset. A key request without a seed is
    NRC `22`.
15. **Write `0x2E D010`.** Check the session first (`7F 2E 7F` in default), then lock
    (`7F 2E 33`), then DID (`7F 2E 31`), then length 5 (`7F 2E 13`); success is `6E D0 10`.
16. **Flow control in `main.c`.** The diag thread must send the FF, wait for a flow-control
    frame on `0x7E8` (queue it from `handle_diag_rx` when PCI `0x3`), apply `vg_isotp_tx_fc`,
    then send consecutive frames at least STmin apart. Reply `7F <sid> 78` only if an
    answer cannot be produced within 50 ms.
17. **Diagnostic routing and firewall.** Handle `0x7E0` in `on_body` and send `0x7E8` on
    `can_body`; `0x7E8` is allowed in `no-flood` and is not a firewall leak. Do not let a
    body `0x7E0` frame reach pt, and do not echo `0x310`.
18. **Final check pass.** Run `bash /workspace/scripts/entrypoint.sh` and inspect every
    check: `uds-read` checks the VIN is 20 bytes with FF + 2 CF and CF gaps >= 5 ms and
    waits for the FC; `uds-security` checks `35,35,36`, `37`, unlock and the final `0x2E`
    after S3 (`7F` or `33`); `uds-timing` checks every first response <= 50 ms. Replay the
    printed seed/phase with `VG_SEED=... GW_PHASE_US=...` if you want the same run again.
19. **P2 and the 0x78 pending response.** `uds-timing` looks at the first response after
    every request: it must arrive within 50 ms (P2). If a request needs longer, send
    `7F <sid> 78` first and the final response later; do not delay the first response while
    packing a multi-frame read.
20. **Lockout, attempts and session changes.** The third wrong key returns NRC `0x36` and
    starts the 2 s delay; a `27 01` during that delay is NRC `0x37`. A change of session
    (`0x10`) and an S3 timeout both clear the seed and unlock state; a successful unlock
    resets the wrong-key count. A key request before any seed is NRC `0x22`.
21. **NRC order and unknown services.** Check service support (`0x11`), then session
    (`0x7F` for `0x2E` in default), then security (`0x33`), then DID (`0x31`), then length
    (`0x13`); unsupported subfunctions return `0x12`. The tester expects these codes
    exactly, including the `0x2E` after S3 returning `0x7F` or `0x33`.
22. **Multi-frame read layout.** `0x22 D001` is 51 bytes: `62 D0 01` followed by 12
    big-endian uint32 counters in message order `0x101, 0x110, 0x130, 0x1A0`, three per
    message (DLC, CRC, counter). Segment it as FF plus seven CFs; the tester counts frame
    gaps and compares the values with the bus logs.
23. **Level 2 host tests.** At level 2 `native-tests` compiles the trusted suite against
    `gw_e2e.c gw_cluster.c gw_doors.c vg_codec.c gw_isotp.c gw_uds.c`; a failure names the
    vector (`test_isotp`, `test_uds`, `VECTORS`, `UDS_VECTORS`). Read `host_tests.log` in
    the output directory before the first Renode run.
24. **Reading the report and replaying.** The report lists failed checks with the time,
    frame and accepted value, the UDS transcript and the drop counters from the gateway
    console; `logs/n4.log` has the `UDS_STEP` lines and `logs/n2.log` your own UART lines.
    Replay any run with the seed line printed first in the log:
    `VG_SEED=<seed> GW_PHASE_US=<phase> bash /workspace/scripts/entrypoint.sh`.
