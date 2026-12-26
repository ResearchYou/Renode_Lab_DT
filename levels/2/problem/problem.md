# ColdGate, level 2: a gateway that survives its clients

The cold-room gateway of level 1 has been in service for a month. The SCADA and the panel on the office Ethernet now share the dispatcher's network with other tools: clients stall in the middle of a request, send eight requests in one TCP segment, close and reconnect, and send writes to unit 0. The gateway must still keep one transaction at a time on the RS-485 bus, every answer to its own asker, and the bus quiet when the standard says so.

You start from a finished level 1: `mbap_parse`, `mbap_build`, `crc16_modbus`, `rtu_build`, `rtu_rx_byte`, `rtu_rx_done`, `rtu_check`, `transact`, `answer_exception` and the two-client polling loop work and pass R1 to R14. **New is the work marked TODO 12 to TODO 16 in `gateway.c`:** a bounded queue per client with `0x06` when full, stall and close handling, broadcasts on unit 0, reserved units, and wrong lengths and protocol ids.

The story in five lines:

1. Level 1's gateway serves two clients over one Modbus RTU bus, one transaction at a time.
2. Now a client stalls mid-request, pipelines eight requests in one segment, closes and reconnects, and sends broadcasts.
3. A late reply must never answer a later request, and a client that stops mid-request must not hold up the other.
4. Reserved unit ids get `0x0A` without touching the bus; a wrong length closes only the connection that sent it.
5. The bus rests 100 ms after a broadcast, and pipelined requests are answered, in order, without starving the other client.

## 1. What you start from and what is new

The level 2 starter is the level 1 solution: the four files in `firmware/src/` run the two-client poll loop, the reply receiver and the exception path of level 1 unchanged. Its five TODO comments are where level 2's work goes. The given files (`firmware/include/`, `main.c`, `rs485.c`, `prj.conf`, `app.overlay`, `CMakeLists.txt`, `firmware/tests/`) are as in level 1 and are replaced by the grader's copies before the build. You write `gateway.c` (and `rtu_rx.h`, `mbap.c`, `rtu.c` if you change them); you may add files to `src/`.

| File | Function | TODO | What is new |
|---|---|---:|---|
| `gateway.c` | queue: `q_push`, `q_next`, round robin | TODO 12 | bounded queue per client (size 4 or 16); answer `0x06` at once when full; round robin between clients |
| `gateway.c` | stall and close handling | TODO 13 | keep polling both during a stall; free socket, slot, buffer and queue on close; accept the next connection; flush a late reply before a new request |
| `gateway.c` | `broadcast` | TODO 14 | unit 0 goes on the bus once, no reply is awaited or sent, bus rests 100 ms |
| `gateway.c` | reserved units | TODO 15 | unit ids 248 to 255 answer `0x0A` at once, never on the bus |
| `gateway.c` | wrong lengths, protocol id | TODO 16 | length 0, 1 or above 254 closes only that connection; protocol id not 0 is skipped unanswered |

What already works in the starter (R1 to R14): two clients connected at once within 500 ms; MBAP header copied exactly; split requests served; one bus frame per request with the right unit, PDU and CRC; silence 2.0 ms before a request and no gap over 860 us inside it; a reply taken whole despite pauses of 300 to 600 us and forwarded within 50 ms; device exceptions forwarded unchanged; a dead unit answered `0x0B` in 200 to 500 ms while the other client is answered within 1.2 s; a broken reply answered `0x0B` within 500 ms; one transaction outstanding; one response per request with its own device's data; nothing unasked on the bus and no cache. The starter fails `queue`, `broadcast` and `bad-requests`, and passes the other twelve checks (15 of the 18 with `build`, `native-tests` and `trusted-inputs`).

## 2. The wire

All numbers are big-endian in Modbus TCP; the RTU CRC is the exception, sent low byte first. References: MB-AP (Modbus Application Protocol V1.1b3), MB-SL (Modbus over Serial Line V1.02) and MB-TCP (Modbus Messaging on TCP/IP Implementation Guide V1.0b).

**MBAP header** (Modbus TCP), 7 bytes, then the PDU:

| Bytes | Field | Value |
|---|---|---|
| 0-1 | transaction id `tid` | copied from the request into the response |
| 2-3 | protocol id `proto` | 0 |
| 4-5 | length | unit id (1) + PDU length |
| 6 | unit id `unit` | RTU address; 0 is a broadcast, 248 to 255 are reserved |
| 7.. | PDU | 1 to 253 bytes; first byte is the function code |

A request read of one holding register (function `03`, address `0000`, quantity `0001`, unit 1) with transaction id `1234`:

```
12 34 00 00 00 06 01 | 03 00 00 00 01       MBAP header | PDU
```

**Modbus RTU frame**: unit id, PDU, CRC-16/MODBUS low byte first.

```
01 | 03 00 00 00 01 | 84 0a      unit | PDU | CRC (low 84, high 0a)
```

The CRC starts at `0xFFFF` and uses reflected polynomial `0xA001`, over unit and PDU bytes. The reply from unit 1 carrying `0x002A` is:

```
01 | 03 02 00 2a | 39 9b          unit | function 03, byte count 02, value 002A | CRC low 39, high 9b
```

The bytes were computed with the tree's own model:

```
PYTHONPATH=. python3 -c "from trusted.model.cg_plan import crc16; print(crc16(bytes.fromhex('010300000001')).to_bytes(2,'little').hex())"
```

which prints `840a`. T3.5 is 1.75 ms of silence (the end of an RTU frame; the check for R5 accepts 1.9 ms and the rule is 2.0 ms), T1.5 is 860 us (largest gap inside a frame). A good reply can arrive in two or three parts, pauses 300 to 600 us.

**Exception reply PDUs** have the function code with bit `0x80` set, then one byte code:

| Code | Name | When the gateway sends it |
|---|---|---|
| `0x0B` | gateway target device failed to respond | a silent, absent or broken reply: 200 to 500 ms after the request left the bus, or within 500 ms of a broken reply's request |
| `0x0A` | gateway path unavailable | reserved units 248 to 255 at once, within 100 ms, never on the bus (R21) |
| `0x06` | server device busy | a pipeline request that finds the queue full, at once within 100 ms, never on the bus (R18) |
| `0x04` | server device failure | not the answer to a dead unit here: a gateway that sends `0x04` for a timeout fails `no-answer`; a device may return it and you forward it unchanged |
| `0x01`, `0x02` | illegal function, illegal data address | sent by a device and forwarded unchanged (R8) |

## 3. Rules R15 to R22 (new at level 2)

Each rule is listed with the check that judges it; numbers are the ones you must meet. The level 1 rules R1 to R14 still hold in every run.

| Rule | The rule in your gateway | Limit | Check |
|---|---|---|---|
| R15 | A reply that arrives after its timeout is never given to a later request; flush stale receive bytes before sending a new request. | exact | `late-reply` |
| R16 | A client that stops in the middle of a request does not hold up the other; its request is served when completed. | other client within 250 ms; stall 1 to 3 s | `stalled-client` |
| R17 | After a client closes, also in the middle of a request, a new connection is accepted and gets no old answer; 8 times in a run. | accepted within 500 ms | `reconnect` |
| R18 | Up to 8 requests sent back to back are each answered: with their reply, or at once with exception `0x06`; per client they reach the bus in the order sent. | `0x06` within 100 ms; at least 4 of the 8 served | `queue` |
| R19 | A backlog of one client does not delay the other's request by more than one transaction. | at most 1 of the backlog starts between its arrival and its start | `queue` |
| R20 | A write to unit id 0 is sent as a broadcast, gets no response, and the bus rests afterwards. | next request at least 100 ms later | `broadcast` |
| R21 | Unit ids 248 to 255 are answered with exception `0x0A` and do not reach the bus. | within 100 ms | `bad-requests` |
| R22 | An ADU with protocol id not 0 is skipped unanswered; a length of 0, 1 or above 254 closes that connection only. | close within 500 ms | `bad-requests` |

Reference values: response timeout 300 ms (200 to 450 ms is accepted), silence before a request 2.5 ms, queue size 4 or 16 (bounded; must not drop silently), round robin between the two clients. A late reply arrives 600 ms after its request, only if the bus stayed quiet; both clients pause 1 s and the same request is then sent again. Stalls are 3 to 9 bytes followed by a pause of 1 to 3 s. Pipelines are 4 requests in one segment twice and 8 once, while the other client sends one in the middle. The eight close/reconnect cycles of `panel` are half mid-request; the two wrong lengths at the end are 300 and 1. A broadcast moves coils on both devices; the other client starts a request 2 ms after it. Reserved units are drawn at 48.8 s and 49.3 s. A wrong protocol id comes before a good request in the same segment.

## 4. How you are graded

Your files are compiled for the board; the 78 host cases of `mbap_parse`, `mbap_build`, `crc16_modbus`, `rtu_build`, `rtu_check` and `rtu_rx` run on the host with values drawn per run; then the five machines run for 60 s of simulated time. If the build or host suite is red the run stops there. What the gateway prints is in the report and not graded.

The quick check compiles `mbap.c` and `rtu.c` with the sample tests, no simulation: `bash /workspace/firmware/tests/run.sh`; it costs about one second. The full run is `bash /workspace/scripts/entrypoint.sh`: it builds Zephyr, runs the host suite, the 60 s simulation of five machines, and writes `/workspace/output/results.json` and `/workspace/output/report.html`. It costs about 2.5 to 3 minutes (about 160 s on a worker: build, host suite, then 60 virtual seconds of five machines). `CG_SEED=<n>` replays a draw; `CG_RUN_ANYWAY=1` keeps going after a red host suite for mutant matrices only.

The report shows the score, the first failing required check ("Start here") with `expected` (the limit), `actual` (the measured value), `at` (virtual time) and a hint, every check with its weight and verdict, progress beyond the starter (`task`), the logs of the gateway and trusted nodes, and a void banner when the platform failed (exit 3; the run does not count).

| Check | Requirements | Passes when |
|---|---|---|
| `build` | - | the firmware compiles |
| `native-tests` | - | all 78 host cases return the right raw values |
| `trusted-inputs` | - | your build left the grader's files unchanged |
| `run-completes` | - | the simulation reached the end of its plan and every trusted node logged its END line |
| `two-clients`, `mbap`, `rtu-request`, `bus-timing`, `replies`, `no-answer`, `broken-reply`, `own-answer` | R1 to R14 | as in level 1, judged now over all level 1 requests of the 60 s plan |
| `late-reply` | R15 | the `late_repeat` request gets its own new reply, never the stale late one |
| `stalled-client` | R16 | the other client's request is answered within 250 ms during each stall |
| `reconnect` | R17 | 8 close/reconnect cycles, each CONNECTED within 500 ms, no old answer on a new connection |
| `queue` | R18, R19 | every pipelined ADU answered (a `0x06` within 100 ms), order kept, at most 1 backlog REQ ahead of the other client |
| `broadcast` | R20 | one bus frame per broadcast, no response, both devices hear it, next bus frame at least 100 ms later |
| `bad-requests` | R21, R22 | reserved units answer `0x0A` within 100 ms off the bus, wrong protocol skipped, wrong length closes only that connection |

Checks need at least one positive fact: a silent gateway fails every run check; a wanted state that never happened fails with that reason. The 15 run checks at level 2 are `two-clients`, `mbap`, `rtu-request`, `bus-timing`, `replies`, `no-answer`, `broken-reply`, `own-answer`, `late-reply`, `stalled-client`, `reconnect`, `queue`, `broadcast`, `bad-requests`; with `build`, `native-tests` and `trusted-inputs` there are 18 rows.

## 5. Where to start

1. TODO 12 (queue): keep a bounded queue per client (4 or 16) and take one request in turn from each client; answer `0x06` at once when the queue is full; never let a request answered `0x06` reach the bus.
2. TODO 13 (stalls and closes): read with non-blocking `zsock_poll`; a partial request stays in its client's buffer while the other client is served; EOF closes that socket, clears its buffer and frees its slot; flush the RS-485 receive queue before sending a new request.
3. TODO 14 (broadcast): unit 0 is sent once with `rtu_build(frame, 0, pdu, n)`, no reply is read, the client gets nothing, and `k_usleep` keeps the next frame at least 100 ms away.
4. TODO 15 and TODO 16: at parse time, reserved units get `0x0A`; protocol id not 0 is skipped by its length; a negative `mbap_parse` closes only that client.
5. Run the full run and read the report; the check detail names the request `n=` and what it saw.

- `renode/README.md` describes the emulated hardware. Do not measure latencies or read other timers.
- Hints, from gentle to specific, are available from your instructor.

## 6. Glossary

- **Modbus TCP**: Modbus over TCP; an ADU is a 7-byte MBAP header and a PDU on port 502. The **MBAP header** is `tid` (2 bytes), `proto` (2 bytes, 0), length (2 bytes, = unit + PDU bytes) and `unit` (1 byte), big-endian. `mbap_parse` returns total ADU length (6 + length), 0 when more bytes are needed, negative for a length of 0, 1 or above 254; `mbap_build` copies `tid` and `unit`, writes protocol id 0 and length n + 1.
- **unit id, reserved**: the RTU address; 0 is a broadcast; 248 to 255 are reserved and answered `0x0A` at once without reaching the bus; 1 to 247 are devices. A **twin window** gives two requests the same `tid` and function on different units and addresses.
- **PDU**: function code and data, 1 to 253 bytes. The gateway forwards any PDU and does not interpret the function code. An **exception** reply has function | `0x80` and a code; device exceptions `0x01` and `0x02` are forwarded unchanged (R8). The gateway's own codes are `0x0B` (gateway target device failed to respond, for a silent, absent or broken unit), `0x0A` (gateway path unavailable, reserved units), `0x06` (server device busy, queue full). `0x04` (server device failure) is not the timeout code here; a gateway that sends `0x04` for a timeout fails `no-answer`.
- **RTU frame, CRC-16/MODBUS**: unit, PDU, CRC low byte first; reflected polynomial `0xA001`, start `0xFFFF`. Worked frame `01 03 00 00 00 01` has CRC `84 0a` (low `84` first); reply `01 03 02 00 2a` has CRC `39 9b`; computed with the tree's `crc16`. T3.5 is 1.75 ms (frame end; check accepts 1.9 ms, rule 2.0 ms); T1.5 is 860 us (largest gap inside a frame). **silence** is us since the previous bus frame; **gap** is the largest pause inside a frame; `end=` is the time of a reply's last byte. `rtu_check` returns PDU length or negative; `rtu_build` builds; `rtu_rx_byte`, `rtu_rx_done` receive; `rs485_send`, `rs485_get`, `rs485_flush` are the given bus calls; `SILENCE_US` is the 2.5 ms before a request.
- **split, buffer, short, partial, recv**: TCP keeps no message borders; a request can arrive over 2 or 3 segments with pauses 5 to 50 ms (**short** read, **partial** ADU) and must be served like a whole one (R3). A pipeline puts 4 (`pipe4`) or 8 (`pipe8`) requests in one segment, and `pipe_other` is the other client's request 10 to 60 ms in.
- **transaction, transact, reply latency, timeout**: one request on the bus and its reply; one outstanding at a time. The response timeout is 300 ms (200 to 450 ms accepted). **reply latency** is from the device's last byte to the client's RX (limit 50 ms, check 52 ms); `replies` requires a reply in parts (R6), a whole reply (R7) and an exception reply (R8); a missing one is **wanted state never happened**. A reply **cut** into **parts** with pauses 300 to 600 us is still one frame.
- **late, late_repeat, stale**: a **late** reply arrives 600 ms after its request if the bus stayed quiet; the same request is repeated 1.2 s later (`late_repeat`) and must get its own new reply, never the stale late one (R15). Flush stale receive bytes before sending a new request.
- **stall, stalled-client**: a client sends 3 to 9 bytes then pauses 1 to 3 s; the other client must be answered within 250 ms meanwhile; the stall request itself is served once complete (R16).
- **close, reconnect, EOF, conn**: 8 close/reconnect cycles of `panel` per run, half with half a request, some with a request on the bus; each CLOSE is followed by CONNECTED within 500 ms, and a new connection gets no old answer (R17). The client logs `CLOSE`, `EOF`, `CLOSED_BY_SERVER`, `NOCLOSE`, `conn=`; freeing the slot and clearing the buffer is yours.
- **queue, 0x06, round robin, backlog, served**: a bounded queue per client (size 4 or 16); a request that finds it full is answered at once `0x06` within 100 ms and never goes on the bus; per client requests reach the bus in order; round robin between clients means at most 1 of the other client's backlog REQ starts ahead of a request (R19). In every pipeline at least 4 of the 8 ADUs must be **served** with their own reply; count of pipeline ADUs served and backlog REQs ahead are **counted** limits.
- **broadcast, QUIET, bcast_follow, turnaround**: a write to unit 0 goes on the bus once, no reply is awaited, the client gets no response and logs `QUIET` with `rx_bytes=0`; both devices see it (`REQ`); the next bus frame is at least 100 ms later (the check accepts 95 ms); a following request of the other client is `bcast_follow` and must be answered (R20).
- **proto_id, len300, len1, skipped**: an ADU with protocol id not 0 (event `proto_id`) is skipped unanswered and not on the bus; a wrong length of 300 (`len300`) or 1 (`len1`) closes only that connection within 500 ms (`CLOSED_BY_SERVER` for that client, no `EOF` in the other client's log); then the client reconnects and its next request is `after_reconn` (R22).
- **silent, absent, slow, dead, broken reply**: a silent unit does not answer, an absent one has no device, a slow one delays 130 to 150 ms. Each dead request gets `0x0B` (function | `0x80`, code `0x0B`) 200 to 500 ms after its bus frame; the other client within 1.2 s. A **broken reply** is bad CRC (`bad_crc`), **truncated**, wrong address (`wrong_addr`) or wrong function (`wrong_func`): never forwarded, `0x0B` within 500 ms (`broken-reply` R10). `0x0B after ... us` names the timing. A response `not what the device sent` or `answered without its device` fails `replies` or `own-answer`; an **exception** code `01`/`02` is forwarded unchanged (R8).
- **own-answer, cache, retry, unasked, coil**: one response per request on its own connection with its own device's PDU, one bus frame per request (R12); no cache and no retry, nothing unasked on the bus (R13); a coil write is counted and a broadcast moves coils on both devices (R20). `two-clients` checks both CONNECTED within 500 ms and a response within 2 s of each TX; R1 to R14 are as in level 1.
- **logs, facts, checks, report, void**: `scada.log` and `panel.log` have `CONNECTED`, `CONNFAIL`, `TX`, `RX`, `QUIET`, `CLOSE`, `EOF`, `CLOSED_BY_SERVER`, `NOCLOSE`, `STAT`, `END` lines with `n=`, `hex=`, `conn=`, `again=`; `fridge.log` and `rack.log` have `REQ` (`rule=`, `off=`, `silence=`, `delay=`, `act=`), `TX` (`end=`, `gap=`, `parts=`, `cut=`, `hex=`), `DROPPED`, `COIL`, `STAT`, `END`; `frames.txt` has every frame. Times are us (microseconds) of virtual time. A check id such as `late-reply`, `stalled-client`, `reconnect`, `queue`, `broadcast`, `bad-requests` is a row of the report with `expected` (the limit), `actual` / `got` (measured), `passed` or `failed`, `verdict` `pass`, `fail` or `void`; a **void** run has `void: true`, `verdict: "void"` and does not count. `n=` is the request number, `never sent: the client was held up`, `held up`, `responses`, `no response`, `during the stall of`, `limit`, `facts`, `judged`, `seed`, `draw`, `plan`, `simulation`, `grader`, `firmware`, `host`, `native-tests`, `host suite`, `pure functions`, `build`, `trusted-inputs`, `run-completes`, `trusted`, `files`, `unchanged`, `labkit`, `validator`, `instrument`, `results.json`, `json`, `yaml`, `report`, `problem`, `board`, `window`, `section`, `pass`, `fail`, `required`, `weight`, `group`, `functional`, `timing`, `robustness`, `security`, `findings`, `verdicts`, `values`, `stop_after`, `cg_checks`, `check_smoke`, `cg_plan`, `__main__`, `crc16`, `rtu_build`, `rtu_check`, `mbap_parse`, `mbap_build`, `rtu_rx`, `rx_split`, `rx_empty`, `rx_two`, `0x0a`, `0x0b`, `0x06`, `0xa001`, `0xffff`, `02x`, `04x`, `t3`, `r0` to `r22`, `two`, `bytes`, **PASS** / **FAIL** sample lines.
- **host suite cases**: the 78 cases are named `crc-0`, `crc-1`, `crc-9`, `crc-256`, `crc-rN`; `parse-whole-N`, `parse-short-N`, `parse-length-0`, `parse-length-1`, `parse-length-255`, `parse-length-300`, `parse-two-bytes`; `build-N`; `rtubuild-N`; `check-good-N`, `check-bad-crc`, `check-bad-unit`, `check-bad-function`, `check-short`; `rx-empty`, `rx-empty-late`, `rx-whole-N`, `rx-paused-N`, `rx-two-frames`. A **good** case returns the expected value; a **bad** case must be refused (negative); **two frames** checks the newer frame replaces the older after silence.
- **more names in the checks**: `exc01` and `exc02` name requests a device answers with exception 0x01 or 0x02; `headers` are MBAP headers; the `listener` is the server socket accepting connections, and `sockets` are the client connections; `promptly` means within the latency limits; an `error` or an `unreadable` report names a log that could not be read; `caching` is answering from memory without a bus frame, and `counts` are the counted limits; `nobody asked` means an unasked bus frame; `appears` and `follows` describe a request seen on the bus or after another; `seen` is a wanted state that was logged; a value that `reaches` a limit or `matches` a saved reply is compared with it.
- **levels, processes**: level 1 ends at 32 s of simulated time and level 2 at 60 s; the five machines are the gateway, `scada`, `panel`, `fridge` and `rack`; the RS-485 bus is `usart6` at 19200 8E1 in the simulation (`CAL_BUS_CHAR_US 0`, no line time); `k_sleep`, `k_usleep` and `zsock_poll` are available; a loop without a wait is stopped. **back-to-back** exchanges have reply delay 5 to 15 ms. The report's `task` shows progress beyond the starter; a red build or host suite ends the run there.