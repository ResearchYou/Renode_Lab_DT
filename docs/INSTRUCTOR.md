# ColdGate for the instructor

What the grader looks at, who can write it, which runs void, and how far the reference stays
from each limit.  How the bench works is in [TRUSTED.md](TRUSTED.md) and [TWIN.md](TWIN.md); the
design is in the hub's `factory/plans/modbus-gateway/SPEC.md`; margins are in
[margins.json](margins.json).

## Evidence: who writes it

The gateway reaches the trusted side through Ethernet frames to two trusted Modbus TCP clients
and RS-485 bytes to two trusted Modbus RTU devices.  `scada.log` and `panel.log` are written by
the two trusted client ELFs and `fridge.log` and `rack.log` by the two trusted device ELFs, all
built into the image at image-build time; `frames.txt` is written by the trusted hook on
`switch.FrameProcessed`.  The gateway's console (`gw.log`) is shown to the participant and never
read by a check.

| Check | Requirement | Trusted evidence source (file and line kind it reads) | Can the firmware write it? |
|---|---|---|---|
| `build` | - | `west build` exit code and the ELF fetched from the sandbox | No. A build failure or no ELF fails the run at the build |
| `native-tests` | - | Host suite of the pure functions through `labkit.hostjudge`: `trusted/native/driver.c` returns raw values for `mbap_parse`, `mbap_build`, `crc16_modbus`, `rtu_build`, `rtu_check` and the `rtu_rx` calls and `trusted/native/suite.py` judges them outside the participant's process (78 cases, inputs drawn per run) | No. The functions return raw values, not a verdict |
| `trusted-inputs` | - | SHA-256 of `/workspace/harness`, `/workspace/scripts` and `/opt/labkit` before and after the participant's build and host suite; quick records of the SDK | No. They run as another user |
| `run-completes` | - | Renode exit code, the end-marker file `LABKIT_END_FILE`, and the `END` line of all four trusted logs; void rules below | No. They can end the run early and then fail it |
| `two-clients` | R1 | `scada.log` and `panel.log` `CONNECTED took=` and `RX` times after each `TX` | No. Only by connecting and answering both |
| `mbap` | R2, R3 | `scada.log`/`panel.log` `RX` bytes: transaction id, protocol id, length, unit; every `split` op answered | No. Only by the response headers and answers |
| `rtu-request` | R4 | `fridge.log` `RX` lines (each frame the gateway put on the bus), `rack.log` `TX` matched away, device `REQ rule=` lines | No. Only by the frames on the wire |
| `bus-timing` | R5, R11 | `fridge.log` `RX silence=` and `gap=`; device `REQ off=`; the order of bus frames against device `TX` times | No. Device clocks and the UART timestamps are trusted |
| `replies` | R6, R7, R8 | `scada.log`/`panel.log` `RX hex=` against `fridge.log`/`rack.log` `TX hex=` and `end=` times; `TX parts=` | No. Only by forwarding the device's own PDU in time |
| `no-answer` | R9, R14 | client `RX` PDU `83/84..0b` and its time against the device `RX` of the request; every response's delay after its `TX` | No. The 0x0B must be within 198 to 502 ms of the bus frame |
| `broken-reply` | R10 | client `RX` PDU `..0b` within 502 ms and no device PDU forwarded for the four broken kinds | No. Only by refusing the bad frame |
| `own-answer` | R12, R13 | all four logs: one `RX` with the matching device PDU per request, one bus frame per request, no unasked frame, coil history | No. The data is the devices' and the frames are logged |
| `late-reply` | R15 | client `RX` of `late_repeat` against the device `TX` `act=late` of the earlier request | No. Only by flushing before sending |
| `stalled-client` | R16 | the other client's `TX` to `RX` during each `stall` op (`first_tx` to `last_tx` from client `TX` lines) | No. Client clocks and the stall are trusted |
| `reconnect` | R17 | `panel.log` `CLOSE ev=reconn_*`, following `CONNECTED took=`, `after_reconn` `RX`, and `RX conn=` against `TX conn=` | No. Only by closing, accepting and answering |
| `queue` | R18, R19 | pipeline `TX`/`RX` of `pipe4`/`pipe8`, `pipe_other` against device `REQ` times and order | No. The order and times are on the bus and at the client |
| `broadcast` | R20 | `fridge.log` `RX` of the broadcast frame, both devices' `REQ`, client `QUIET rx_bytes=`, next bus frame time | No. Coils and the bus rest are trusted |
| `bad-requests` | R21, R22 | `reserved` `RX` PDU `..0a` within 100 ms off the bus; `proto_id` no answer/not on bus; `len300`/`len1` `CLOSED_BY_SERVER` and no `EOF` in the other client's log until its next `TX` | No. The client logs the close |

**Checks whose evidence the firmware can write: 0 of 18.**  What the gateway prints is shown and
never read.  `native-tests` has 78 cases judged at both levels; a red host suite ends the run
before Renode and the other checks are not run.

## Void rules (exit code 3)

A run is void when the grader's instrument could not judge it.  `results.json` has
`void: true`, `verdict: "void"`, `passed: false` and `infrastructure_error: {text, t, events}`;
unjudged checks have `passed: null` and count neither for nor against the score; the report says
the platform could not judge the run and quotes the text and run id.

- `checks.judge_output` returns a problem: a trusted log is missing or cut before its `END`
  line, `plan.json` is not the draw of its seed and level, or a client's `TX` bytes are not a
  prefix of the plan the seed draws while its log is complete.
- A trusted device did not boot or did not log its last line (always), or a client did not,
  when no frame from the gateway's MAC `020000000002` is in `frames.txt` before the stop: the
  gateway could not have caused it.
- `labkit.completion` blames the platform: Renode hit the wall-clock limit (400 s level 1,
  720 s level 2), crashed, ended with a non-zero code with no end marker, or a node never
  booted.
- `labkit.sandbox` raises `SandboxError`, or an exception in the grader's own code occurs; the
  grader records the text and writes the void result.
- A check whose instrument failed is not judged and the run is void.

Not void: the processor budget (240 s level 1, 480 s level 2, three times what the reference
needs) or output limit used up, a client that stopped after frames from the gateway's MAC
reached it, or a trusted node whose receive queue overflowed under gateway traffic: those fail
`run-completes` (exit 1).  A wanted state that never happened fails its check with that reason.

## Wrong gateways and limits

- Level 1 wrong gateways (28 SPEC rows, twin seeds 1 to 1000): [cg05-mutants.md](cg05-mutants.md);
  prediction [cg05-prediction.md](cg05-prediction.md).
- Level 2 wrong gateways (17 SPEC rows plus `l2_queue4` and the level 1 gateways at level 2):
  [cg07-mutants.md](cg07-mutants.md); prediction [cg07-prediction.md](cg07-prediction.md).
- The R22 rule added at cg08 (`bad_length_closes_both` fails `bad-requests` on 200 of 200
  twin seeds; the four accepted gateways pass 200 of 200 at their levels) is in item 0.
- The limits are not moved from the SPEC.  Every margin under 25 % is reported as it is below.

## Margins

Written by `python tests/margins.py` from the reference rows of the two `lab batch` packs
(`~/lab-runs/cg08/l1`, `~/lab-runs/cg08/l2`) and the 1000-seed twin flights (`tests/twin_margins.py`,
`~/lab-scratch/cg08/twin_margins_l2_poll.json`), in the format of SCENARIO_CONTRACT.md.

<!-- margins -->
| Check | Quantity | Limit | Worst, level 1 | Worst, level 2 | Smallest margin |
|---|---|---|---|---|---|
| `bus-timing` | silence before a request (twin + cluster where present) | > 1900 us | 4500 | 4600 | 137% |
| `replies` | reply latency from the device's last byte (twin + cluster where present) | < 52000 us | 2998 | 2689 | 94% |
| `stalled-client` | other client's latency during a stall (twin + cluster where present) | < 250000 us |  | 47002 | 81% |
| `reconnect` | reconnect accept time (twin + cluster where present) | < 500000 us |  | 200 | 100% |
| `broadcast` | next bus frame after a broadcast (twin + cluster where present) | > 95000 us |  | 103500 | 9% |
| `bad-requests` | 0x0A latency (twin + cluster where present) | < 100000 us |  | 200 | 100% |
| `queue` | 0x06 latency (twin + cluster where present) | < 100000 us |  | 400 | 100% |
| `queue` | pipeline ADUs served (at least 4) | >= 4 ADUs | - | 4 | counted |
| `queue` | pipeline ADUs served (at least 4), twin | >= 4 ADUs | - | 4 | counted |
| `queue` | backlog REQs ahead of the other client (at most 1) | <= 1 requests | - | 0 | counted |
| `queue` | backlog REQs ahead of the other client (at most 1), twin | <= 1 requests | - | 0 | counted |
<!-- /margins -->

The cluster rows are the reference rows of the cg08 batches `cg08-l1-batch3` and
`cg08-l2-batch3` (seeds 1, 1, 2, 3; plus the `queue4` row for R18's 0x06).  Twin rows are
marked in `drawn`; R18's 0x06 worst is from the `l2_queue4` twin flight.

Under 25 %: R20 `broadcast`, next bus frame after a broadcast, worst 103501 us of 95000 us at
seed 1 in the cluster (margin 8.9 %) and 103500 us in the twin (8.9 %).  It is reported as it
is; the limit (95 ms, the device turnaround) is not moved.

## Accepted designs

The statement does not forbid any design that meets R1 to R22; `accepted/` holds the slow and
different ones, measured in the host twin and on the board.

| Tree | Level | Design | Twin | Cluster |
|---|---|---|---|---|
| `poll_200` | 1 | one poll loop, reply timeout 200 ms, broadcast rest 100 ms | 200/200 (cg08 item 0, cg09); 1000/1000 level 1 not re-run | cg08 rows, cg09 rows |
| `threads_450` | 1 | one thread per client with a mutex, reply timeout 450 ms | 200/200 (cg08 item 0, cg09) | cg08 and cg09 seed 1 rows pass |
| `l2_poll` | 2 | poll, queue of 8, timeout 300 ms, broadcast rest 100 ms | 1000/1000 (cg09 flight) | cg08 reference rows, cg09 reference rows |
| `l2_queue4` | 2 | queue of 4, answers 0x06 when full | 1000/1000 (cg09 flight) | cg08 and cg09 seed 1 rows pass |
| `l2_queue16` | 2 | queue of 16 | 200/200 (cg08); 1000/1000 (cg09 flight) | twin only |
| `l2_t400` | 2 | one thread per client, timeout 400 ms | 200/200 (cg08); 1000/1000 (cg09 flight) | twin only |
| `l2_t250` | 2 | one thread per client, timeout 250 ms | 200/200 (cg08); 1000/1000 (cg09 flight) | twin only |

The level 2 reference (`reference/level2`, `l2_poll` with `BCAST_REST_US=150000` and its note in
`EXPECTED`) uses the middle of MB-SL's 100 to 200 ms turnaround, not the edge: 1000/1000 twin
draws, next bus frame 153.5 ms after a broadcast (margin 61.6 %).  The accepted trees keep their
own 100 ms rest (margin 8.9 %, reported as it is; the limit is not moved).

## What each level teaches

- **Level 1** (32 s, eight run checks): parse and build the MBAP header of a TCP byte stream;
  reassemble split requests (`mbap_parse` returns 0 for a partial ADU); build and receive Modbus
  RTU frames with CRC-16 and T3.5 silence; serve two clients over one bus, one transaction at a
  time, every answer to its own asker; turn bus failures into exception 0x0B within the 200 to
  500 ms window; forward device exceptions unchanged; never cache or retry.  The usual student
  order is the pure functions (`crc16_modbus`, `mbap_parse`, `mbap_build`, `rtu_build`,
  `rtu_check`), then `rtu_rx_byte`/`rtu_rx_done`, then `transact` and the two-client poll loop.
- **Level 2** (60 s, fifteen run checks): start from the level 1 solution and survive clients that
  misbehave: bounded queues with 0x06 when full and round-robin fairness, stalls, EOF and
  reconnect without leaking a slot or an old answer, late replies flushed before a new request,
  broadcast with no reply and a 100 ms bus rest, reserved units 0x0A at parse time, protocol id
  skip and a wrong length closing only its connection.

## Typical wrong solutions and the check that answers each

From the notes of `trusted/mutations/EXPECTED` (twin seeds 1 to 1000, docs/cg05-mutants.md and
docs/cg07-mutants.md; `l2_poll`'s accepted trees are in the table above).  A row's base tree is
the first field of its note; patches are in `trusted/mutations/` and `trusted/mutations/l2/`.

### Level 1

| Mutant | Always fails | Sometimes fails | What is wrong |
|---|---|---|---|
| `always_0b` | bus-timing, no-answer, own-answer, replies, rtu-request | - | Answers |
| `one_client` | broken-reply, mbap, no-answer, own-answer, rtu-request, two-clients | - | The |
| `own_tid` | mbap | - | mbap_build |
| `length_is_pdu` | mbap | - | mbap_build |
| `unit_fixed_in_answer` | mbap | - | mbap_build |
| `one_recv_one_request` | mbap, own-answer, rtu-request | - | serve |
| `crc_high_first` | no-answer, own-answer, replies, rtu-request | - | rtu_build |
| `crc_init_0` | no-answer, own-answer, replies, rtu-request | - | crc16_modbus |
| `address_fixed_1` | no-answer, own-answer, replies, rtu-request | - | rtu_build |
| `pdu_truncated_12` | own-answer, rtu-request | - | Requests |
| `no_silence` | bus-timing | - | transact |
| `silence_1ms` | bus-timing | - | SILENCE_US |
| `sleep_between_bytes` | bus-timing | - | rs485_send |
| `no_wait_for_reply` | bus-timing, no-answer, own-answer, replies | - | transact |
| `reply_is_first_read` | replies | - | The |
| `exception_becomes_0b` | replies | - | After |
| `no_crc_check` | broken-reply | - | rtu_check |
| `no_address_check` | broken-reply | - | rtu_check |
| `no_function_check` | broken-reply | - | rtu_check |
| `timeout_100ms` | no-answer, replies | bus-timing, own-answer | The |
| `timeout_2s` | broken-reply, no-answer, own-answer, rtu-request, two-clients | - | The |
| `silent_no_response` | broken-reply, no-answer, own-answer, rtu-request | - | No |
| `code_04_for_timeout` | broken-reply, no-answer | - | The |
| `answer_to_last_accepted` | broken-reply, mbap, no-answer, own-answer, rtu-request, two-clients | - | One |
| `route_by_tid` | mbap, own-answer | - | An |
| `retry_once` | broken-reply, no-answer, own-answer | - | A |
| `periodic_poll` | bus-timing, own-answer | - | The |
| `read_cache_1s` | own-answer, rtu-request | broken-reply, no-answer | The |

### Level 2

| Mutant | Always fails | Sometimes fails | What is wrong |
|---|---|---|---|
| `no_flush_before_send` | bad-requests, broadcast, late-reply, queue, reconnect, replies, stalled-client | - | transact |
| `blocking_recv_exact` | stalled-client | replies, two-clients | after |
| `no_close_on_eof` | bad-requests, reconnect | - | EOF |
| `buffer_kept_across_connections` | reconnect | bad-requests | neither |
| `drop_when_full` | queue | - | the |
| `lifo_queue` | queue | - | the |
| `fifo_global` | queue | - | one |
| `broadcast_waits_reply` | broadcast | - | unit |
| `no_turnaround` | broadcast | - | the |
| `reserved_to_bus` | bad-requests | - | reserved |
| `protocol_id_ignored` | bad-requests | - | an |
| `turnaround_50ms` | broadcast | - | the |
| `busy_but_served` | own-answer, queue | - | a |
| `bad_length_closes_both` | own-answer | two-clients | a |
| `stall_closes_client` | stalled-client | - | a |
| `old_reply_to_new_connection` | reconnect | - | a |
| `reserved_silent` | bad-requests | - | reserved |

Solutions and controls are not wrong solutions: `poll_200`, `threads_450`, `l2_poll`, `queue4`
(`accepted/l2_queue4`), `l2_queue16`, `l2_t400` and `l2_t250` are `pass` rows, and `silent` is a
`class=red-team` control that fails every run check.

## Stand-in starters and baseline

Level 1 is the four files with the participant's pure functions empty (`mbap.c`, `rtu.c`,
`rtu_rx.h` with TODO 1 to 8) and a starter `gateway.c` that accepts ONE client and answers
every request with exception 0x0B (TODO 9 to 11): it fails `native-tests` with its empty
`mbap.c` and `rtu.c`, so the red host suite ends the run before Renode and the measured
baseline is `build` and `trusted-inputs`.  A sample host suite (`firmware/tests/run.sh`) is
given for the quick check.  Level 2 is the level 1 reference
(`accepted/poll_200`), which runs all fifteen checks and fails `queue`, `broadcast` and
`bad-requests`; its baseline is the fifteen checks it passes.  `CG_SEED` replays a seed;
`CG_RUN_ANYWAY=1` runs the emulation after a red host suite for mutant packs and records it in
`run.matrix_only`.