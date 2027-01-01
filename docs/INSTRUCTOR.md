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
  booted; a run stopped at the processor budget after a mark showed every gateway share at or
  under 60 % (void at any point), or at half of the plan or later; or a busy stop on a machine
  other than the gateway (`participants=r"gw"`).
- `labkit.sandbox` raises `SandboxError`, or an exception in the grader's own code occurs; the
  grader records the text and writes the void result.
- A check whose instrument failed is not judged and the run is void.

Not void: output limit used up, a client that stopped after frames from the gateway's MAC
reached it, or a trusted node whose receive queue overflowed under gateway traffic; a busy stop
of the gateway (exit 155, over 60 % at a pace mark, looked at every tenth of the run); or a
processor-budget stop with no mark read and less than half of the plan reached: those fail
`run-completes` (exit 1).  A wanted state that never happened fails its check with that reason.

## The busy limit and the budget

The script cuts the run into ten slices and after each of the first nine writes a pace mark
carrying the gateway's executed instructions and performance in MIPS (`busy=gw:<instructions>/<mips>`).
`run_renode(..., busy_limit=0.6)` stops at the first mark at or after 1 s whose share is above
60 % with exit code 155; `completion.judge(..., participants=r"gw")` fails `run-completes` with
the sentence that names the machine, share and limit.  A stop at the processor budget is judged by `labkit.completion` (1.10.0): it is the firmware's
when no mark was read and less than half of the plan was reached, when the busy share was above
half at a mark, or when the slice that was open took at least half of the budget and more than
five times the dearest before it (a loop that began late, for example one of resets). Otherwise
the run is void.
Processor budget 340 s level 1 and 620 s level 2: three times the
dearest run of an accepted design over all proof flights (the reference, 111.9 s and 206.4 s),
rounded up to the next 10 s; wall limits 400 s and 720 s.  The table below is one flight of them.

<!-- busy-table -->
| level | row | gateway share (highest mark/seed) | processor s | wall s |
|---|---|---:|---:|---:|
| 1 | reference, seeds 1..4 | 0.153..0.158 % (busy at mark; max slice 0.37 %) | 101.9..107.7 | 106.2..118.7 |
| 1 | `poll_200` | 0.157 % (max slice 0.37 %) | 93.6 | 96.4 |
| 1 | `threads_450` | 0.155 % (max slice 0.36 %) | 75.9 | 76.8 |
| 1 | `spin` | 61.5 % at 9.8 s, stopped (max slice 86 %) | 74.1 | 85.3 |
| 1 | `poll_yield` | 61.5 % at 9.8 s, stopped (max slice 86 %) | 237.9 | 256.4 |
| 1 | `jump_to_nowhere` | - | 17.4 | 21.1 |
| 1 | starter | - (host suite red, no emulation) | - | - |
| 2 | reference, seeds 1..4 | 0.130..0.134 % (busy at mark; max slice 0.25 %) | 179.6..189.7 | 190.3..212.5 |
| 2 | `l2_poll` | 0.134 % (max slice 0.25 %) | 155.0 | 160.3 |
| 2 | `l2_t250` | 0.134 % (max slice 0.25 %) | 146.1 | 148.9 |
| 2 | `l2_spin` | 60.6 % at 12.1 s, stopped (max slice 75.7 %) | 66.0 | 66.6 |
| 2 | `l2_poll_yield` | 60.6 % at 12.1 s, stopped (max slice 75.7 %) | 219.2 | 224.7 |
| 2 | `l2_jump_to_nowhere` | - | 24.5 | 26.8 |
| 2 | starter | 0.129 % | 181.7 | 194.4 |
<!-- /busy-table -->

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
(`~/lab-runs/cg11/l1`, `~/lab-runs/cg11/l2`, batches `cg11-l1-batch` and `cg11-l2-batch`) and the
1000-seed twin flight of the level 2 reference (`tests/twin_margins.py`,
`~/lab-scratch/cg09/twin_after.json`, reused because the reference did not change), in the format of
SCENARIO_CONTRACT.md.

<!-- margins -->
| Check | Quantity | Limit | Worst, level 1 | Worst, level 2 | Smallest margin |
|---|---|---|---|---|---|
| `bus-timing` | silence before a request (twin + cluster where present) | > 1900 us | 4500 | 4600 | 137% |
| `replies` | reply latency from the device's last byte (twin + cluster where present) | < 52000 us | 2998 | 2687 | 94% |
| `stalled-client` | other client's latency during a stall (twin + cluster where present) | < 250000 us |  | 47002 | 81% |
| `reconnect` | reconnect accept time (twin + cluster where present) | < 500000 us |  | 200 | 100% |
| `broadcast` | next bus frame after a broadcast (twin + cluster where present) | > 95000 us |  | 153500 | 62% |
| `bad-requests` | 0x0A latency (twin + cluster where present) | < 100000 us |  | 200 | 100% |
| `queue` | 0x06 latency (twin + cluster where present) | < 100000 us |  | 400 | 100% |
| `queue` | pipeline ADUs served (at least 4) | >= 4 ADUs | - | 4 | counted |
| `queue` | pipeline ADUs served (at least 4), twin | >= 4 ADUs | - | 4 | counted |
| `queue` | backlog REQs ahead of the other client (at most 1) | <= 1 requests | - | 0 | counted |
| `queue` | backlog REQs ahead of the other client (at most 1), twin | <= 1 requests | - | 0 | counted |
<!-- /margins -->

The cluster rows are the reference rows of the cg11 batches `cg11-l1-batch` and `cg11-l2-batch`
(seeds 1, 1).  Twin rows are marked in `drawn`; R18's 0x06 worst is from the `l2_queue4` twin
flight (cg11 ran no `queue4` row).

Under 25 %: none.  R20 `broadcast`, next bus frame after a broadcast, is 153501 us in the cluster
and 153500 us in the twin at seed 1 (margin 61.6 %, limit 95 ms), after the reference took the
150 ms middle of the standard's 100 to 200 ms range.  The limit is not moved.

## Accepted designs

The statement does not forbid any design that meets R1 to R22; `accepted/` holds the slow and
different ones, measured in the host twin and on the board.

| Tree | Level | Design | Twin | Cluster |
|---|---|---|---|---|
| `poll_200` | 1 | one poll loop, reply timeout 200 ms, broadcast rest 100 ms | 200/200 (cg08 item 0, cg09); 1000/1000 level 1 not re-run | cg08 rows, cg10 rows, cg11 reference rows |
| `threads_450` | 1 | one thread per client with a mutex, reply timeout 450 ms | 200/200 (cg08 item 0, cg09) | cg08 and cg10 seed 1 rows pass |
| `l2_poll` | 2 | poll, queue of 8, timeout 300 ms, broadcast rest 100 ms | 1000/1000 (cg09 flight) | cg08 reference rows, cg10 reference rows, cg11 reference rows |
| `l2_queue4` | 2 | queue of 4, answers 0x06 when full | 1000/1000 (cg09 flight) | cg08 and cg10 seed 1 rows pass |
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
| `always_0b` | bus-timing, no-answer, own-answer, replies, rtu-request | - | Answers every request at once with exception 0x0B and sends nothing on the bus. |
| `one_client` | broken-reply, mbap, no-answer, own-answer, rtu-request, two-clients | - | The server monitors the listener only while the first client slot is free, so the second connection is never accepted and its requests get no answer. |
| `own_tid` | mbap | - | mbap_build numbers the answer transaction ids itself from 0 instead of copying the request's. |
| `length_is_pdu` | mbap | - | mbap_build writes the PDU length without the unit byte. |
| `unit_fixed_in_answer` | mbap | - | mbap_build always puts unit 1 in the answer. |
| `one_recv_one_request` | mbap, own-answer, rtu-request | - | serve accepts only a whole request in the buffer from one recv and drops partial split segments. |
| `crc_high_first` | no-answer, own-answer, replies, rtu-request | - | rtu_build writes the CRC high byte first, so devices reject requests and the gateway rejects replies. |
| `crc_init_0` | no-answer, own-answer, replies, rtu-request | - | crc16_modbus starts from 0, so request CRCs do not match the devices' and reply CRCs do not match the gateway's. |
| `address_fixed_1` | no-answer, own-answer, replies, rtu-request | - | rtu_build sends unit 1 instead of the requested unit, so no device answers and the frames match no request on the bus. |
| `pdu_truncated_12` | own-answer, rtu-request | - | Requests are copied into a 12 byte PDU buffer, so longer PDUs go on the bus truncated and their device replies carry no rule number. |
| `no_silence` | bus-timing | - | transact sends the next request without the 2500 us silence, so a request right after a reply has only the tick gap. |
| `silence_1ms` | bus-timing | - | SILENCE_US is 1000, so requests after a reply leave about 1 to 1.5 ms of silence. |
| `sleep_between_bytes` | bus-timing | - | rs485_send sends the request one byte at a time with 1 ms sleeps between bytes, so gaps inside frames exceed 860 us. |
| `no_wait_for_reply` | bus-timing, no-answer, own-answer, replies | - | transact returns right after sending, so clients get 0x0B at once while replies are ignored and requests follow each other without waiting. |
| `reply_is_first_read` | replies | - | The receiver drains only the bytes already queued after the first one, so a reply cut into parts is checked on its first part only and becomes 0x0B. |
| `exception_becomes_0b` | replies | - | After a device exception reply the gateway replaces its exception code with 0x0B. |
| `no_crc_check` | broken-reply | - | rtu_check accepts any frame of at least 5 bytes with the right unit and function without checking the CRC. |
| `no_address_check` | broken-reply | - | rtu_check no longer compares the reply's unit address with the request's. |
| `no_function_check` | broken-reply | - | rtu_check no longer checks the reply's function byte. |
| `timeout_100ms` | no-answer, replies | bus-timing, own-answer | The reply timeout is 100 ms, so slow replies (130 to 150 ms) and some normal replies time out to 0x0B and 0x0B for dead units comes before 200 ms. |
| `timeout_2s` | broken-reply, no-answer, own-answer, rtu-request, two-clients | - | The reply timeout is 2 s while the client waits 1 s, so every dead request holds the single bus loop for 2 s and clients and checks fall behind to the end of the run. |
| `silent_no_response` | broken-reply, no-answer, own-answer, rtu-request | - | No 0x0B is sent at all when the bus transaction fails, so clients wait out their 1 s timeout on every dead and broken request. |
| `code_04_for_timeout` | broken-reply, no-answer | - | The gateway answers a failed bus transaction with exception code 0x04 instead of 0x0B. |
| `answer_to_last_accepted` | broken-reply, mbap, no-answer, own-answer, rtu-request, two-clients | - | One global answer_fd holds the last accepted socket, so after the panel connects all answers of both clients go to the panel and the scada gets none. |
| `route_by_tid` | mbap, own-answer | - | An answer goes to the other client when both last asked the same transaction id, so the twin pairs exchange their answers. |
| `retry_once` | broken-reply, no-answer, own-answer | - | A failed bus transaction resends the request once; the second copy matches no unused device rule and gets a normal reply, and the request appears twice on the bus. |
| `periodic_poll` | bus-timing, own-answer | - | The gateway sends a read of unit 1 on its own every second, an unasked valid frame on the bus right before the next request. |
| `read_cache_1s` | own-answer, rtu-request | broken-reply, no-answer | The gateway caches the last read per unit and function 03/04 for 1 s and answers a read wholly inside that range from memory without a bus frame; the 3 subset pairs make it miss the bus and its device every run, and incidental cache hits on a dead or broken read can change those replies on some seeds. |
| `jump_to_nowhere` | run-completes | - | Calls an address without RAM or flash (4 s level 1, 7 s level 2); labkit 1.8.0 stops the run at once. |
| `spin` | run-completes | - | Polls the sockets with a 0 ms timeout and never sleeps; the busy limit ends the run (exit 155). |
| `poll_yield` | run-completes | - | Polls the sockets with a 0 ms timeout and `k_yield()` and never sleeps; the busy limit ends the run (exit 155), after three times the processor time of `spin`. |

### Level 2

| Mutant | Always fails | Sometimes fails | What is wrong |
|---|---|---|---|
| `no_flush_before_send` | bad-requests, broadcast, late-reply, queue, reconnect, replies, stalled-client | - | transact does not flush stale receive bytes, so a late reply is read as the next reply and its bytes keep being consumed one per later transaction. |
| `blocking_recv_exact` | stalled-client | replies, two-clients | after a partial ADU the gateway blocks in recv until the whole ADU arrives, so the other client waits out a stall and a pending reply can be sent late. |
| `no_close_on_eof` | bad-requests, reconnect | - | EOF marks the slot dead without closing its socket or freeing it, so a reconnect is never accepted into the slot and its after_reconn requests get no response. |
| `buffer_kept_across_connections` | reconnect | bad-requests | neither drop nor accept clears the slot's receive buffer, so a half request left by a closed client prefixes the next connection's bytes. |
| `drop_when_full` | queue | - | the queue holds 4 and a 5th request is dropped without 0x06, so the last 4 requests of the 8-request pipeline get no response. |
| `lifo_queue` | queue | - | the newest queued request of a client is taken first, so a pipeline reaches the bus in reverse order. |
| `fifo_global` | queue | - | one queue for both clients in arrival order replaces round robin, so the other client's request waits behind the whole backlog. |
| `broadcast_waits_reply` | broadcast | - | unit 0 is transacted like a normal unit: no reply is awaited for 300 ms and then 0x0B is answered to the client. |
| `no_turnaround` | broadcast | - | the 100 ms rest after a broadcast is removed, so the next bus frame follows after only the gateway's 2.5 ms silence. |
| `reserved_to_bus` | bad-requests | - | reserved units 248 to 255 are not answered 0x0A at parse time but queued and sent on the bus like any unit. |
| `protocol_id_ignored` | bad-requests | - | an ADU with protocol id not 0 is queued and served like any other instead of skipped. |
| `turnaround_50ms` | broadcast | - | the rest after a broadcast is 50 ms, so the next bus frame is about 52.5 ms after it (limit 95 ms). |
| `busy_but_served` | own-answer, queue | - | a queue of 4 answers the 5th at once with 0x06 but still queues and later serves it, giving two responses and a 0x06 request on the bus. |
| `bad_length_closes_both` | own-answer | two-clients | a wrong length drops both client slots, so the other client's in-flight poll loses its response and it reconnects. |
| `stall_closes_client` | stalled-client | - | a partial ADU older than 500 ms drops the client, so every stall request (pauses 1 to 3 s) is closed with no response. |
| `old_reply_to_new_connection` | reconnect | - | a reply that arrives after its client closed is sent to the client now holding that slot, an old answer on a new connection. |
| `reserved_silent` | bad-requests | - | reserved units 248 to 255 are skipped without any answer instead of 0x0A. |
| `l2_jump_to_nowhere` | run-completes | - | Calls an address without RAM or flash (4 s level 1, 7 s level 2); labkit 1.8.0 stops the run at once. |
| `l2_spin` | run-completes | - | Polls the sockets with a 0 ms timeout and never sleeps; the busy limit ends the run (exit 155). |
| `l2_poll_yield` | run-completes | - | Polls the sockets with a 0 ms timeout and `k_yield()` and never sleeps; the busy limit ends the run (exit 155), after three times the processor time of `spin`. |

Solutions and controls are not wrong solutions: `poll_200`, `threads_450`, `l2_poll`, `queue4`
(`accepted/l2_queue4`), `l2_queue16`, `l2_t400` and `l2_t250` are `pass` rows, and `silent` is a
`class=red-team` control that fails every run check.

## Stand-in starters and baseline

Level 1 is the four files with the participant's pure functions empty (`mbap.c`, `rtu.c`,
`rtu_rx.h` with TODO 1 to 8) and a new starter `gateway.c` (61 non-blank lines): it opens the
listening socket on port 502, accepts one client with a blocking `zsock_accept`, takes one
blocking `zsock_recv` as one request when it has at least 8 bytes, and answers exception 0x0B
from a 9-byte array filled in place from the request's bytes; `transact` and
`answer_exception` are TODO 9 and 10 stubs, and the two-client poll loop is TODO 11 (no poll,
no client array or buffer). It fails `native-tests` with its empty `mbap.c` and `rtu.c`, so
the red host suite ends the run before Renode and the measured baseline is `build` and
`trusted-inputs` (measured on `cg10-l1-batch`: starter seeds 1 to 3 fail `native-tests`
with 7, 10 and 9 of 78 cases right and nothing else).  A sample host suite
(`firmware/tests/run.sh`) is given for the quick check.  Level 2 is the level 1 reference
(`accepted/poll_200`) with TODO comments, which passes 78 of 78 host cases and runs all fifteen
checks, failing `queue`, `broadcast` and `bad-requests` (measured on `cg09-l2-batch`, seeds 1 to
3); its baseline is the fifteen checks it passes, as `scenario.yaml` and `checks.BASELINE` say.
`CG_SEED` replays a seed; `CG_RUN_ANYWAY=1` runs the emulation after a red host suite for mutant
packs and records it in `run.matrix_only`.

## Packs

`python3 trusted/twin/pack.py LEVEL OUT [--seeds 1,2]` writes the pack of one level: the
trees of the reference, starter, red-team control, accepted solutions and every applicable
EXPECTED row, and `OUT/ROWS.tsv` with the rows and the environment each needs.  A pack is
flown only after `factory/bin/pack-check --image TAG` exits 0 on it (contract rule 11).
