# ColdGate, level 2: a gateway that survives its clients

The cold-room gateway of level 1 has been in service for a month. The SCADA and the panel on the office Ethernet now share the dispatcher's network with other tools: clients stall in the middle of a request, send eight requests in one TCP segment, close and reconnect, and send writes to unit id 0. The gateway must still keep one transaction at a time on the RS-485 bus, every answer to its own asker, and the bus quiet when the standard says so.

## 1. What you start from and what is new

The five machines are your gateway, the clients `scada` and `panel`, and the devices `fridge` and `rack`; unit `ids` are drawn per run. Each client `socket` has a `slot`, a `buffer` and a queue, both `sockets` are polled together, and a blocking `recv` on one client would hold up the other. You start from a finished level 1: `mbap_parse`, `mbap_build`, `crc16_modbus`, `rtu_build`, `rtu_rx_byte`, `rtu_rx_done`, `rtu_check`, `transact`, `answer_exception` and the two-client polling loop work and pass R1 to R14. **New is the work marked TODO 12 to TODO 16 in `gateway.c`:** a bounded queue per client with `0x06` when full, stall and close handling, broadcasts on unit id 0, reserved units, and wrong lengths and protocol ids.

The level 2 starter is the level 1 solution: the four files in `firmware/src/` run the two-client poll loop, the reply receiver and the exception path unchanged, and the five TODO comments mark where level 2's work goes. The given files (`firmware/include/`, `main.c`, `rs485.c`, `prj.conf`, `app.overlay`, `CMakeLists.txt`, `firmware/tests/`) are as in level 1 and are replaced by the grader's copies before the build. You write `gateway.c` (and `rtu_rx.h`, `mbap.c`, `rtu.c` if you change them); you may add files to `src/`. The gateway forwards any PDU without interpreting its `functions`.

| File | Function | TODO | What is new |
|---|---|---:|---|
| `gateway.c` | queue: `q_push`, `q_next`, round robin | TODO 12 | bounded queue per client (size 4 or 16); answer `0x06` at once when full; round robin between clients |
| `gateway.c` | stall and close handling | TODO 13 | keep polling both during a stall; free socket, slot, buffer and queue on close; accept the next connection; flush a late reply before a new request |
| `gateway.c` | broadcast | TODO 14 | unit id 0 goes on the bus once, no reply is awaited or sent, and the bus rests 100 ms |
| `gateway.c` | reserved units | TODO 15 | unit ids 248 to 255 answer `0x0A` at once and never reach the bus |
| `gateway.c` | wrong lengths, protocol id | TODO 16 | length 0, 1 or above 254 closes only that connection; protocol id not 0 is skipped unanswered |

What already works in the starter (R1 to R14): two clients connected at once within 500 ms; MBAP header copied exactly; split requests served; one bus frame per request with the right unit id, PDU and CRC; silence 2.0 ms before a request and no gap over 860 us inside it; a reply taken whole despite pauses of 300 to 600 us and forwarded within 50 ms; device exceptions forwarded unchanged; a dead unit answered `0x0B` in 200 to 500 ms while the other client is answered within 1.2 s; a broken reply answered `0x0B` within 500 ms; one transaction outstanding; one response per request with its own device's data; nothing unasked on the bus and no cache or `retry`. The starter fails `queue`, `broadcast` and `bad-requests`, and passes the other twelve checks (15 of the 18 with `build`, `native-tests` and `trusted-inputs`).

## 2. The wire

All numbers are big-endian in Modbus TCP; the RTU CRC is the exception, sent low byte first. References: MB-AP (Modbus Application Protocol V1.1b3), MB-SL (Modbus over Serial Line V1.02) and MB-TCP (Modbus Messaging on TCP/IP Implementation Guide V1.0b).

**MBAP header** (Modbus TCP), 7 bytes, then the PDU:

| Bytes | Field | Value |
|---|---|---|
| 0-1 | transaction id `tid` | copied from the request into the response |
| 2-3 | protocol id `proto` | 0 |
| 4-5 | length | unit id (1) + PDU length |
| 6 | unit id `unit` | the RTU address; 0 is a `broadcast`, 248 to 255 are `reserved` `units` |
| 7.. | PDU | 1 to 253 `bytes`; first `byte` is the function code |

A request reading one holding register (function `03`, address `0000`, quantity `0001`, unit id 1) with transaction id `1234`:

```
12 34 00 00 00 06 01 | 03 00 00 00 01       MBAP header | PDU
```

**Modbus RTU frame**: unit id, PDU, CRC-16/MODBUS low byte first.

```
01 | 03 00 00 00 01 | 84 0a      unit | PDU | CRC (low byte 84, high byte 0a)
```

The CRC starts at `0xFFFF` and uses reflected polynomial `0xA001`, over the unit id and PDU bytes. Over the bytes `01 03 00 00 00 01` (hex `010300000001`) it is `84 0a`; the reply from unit id 1 carrying `0x002A` is:

```
01 | 03 02 00 2a | 39 9b          unit | function 03, byte count 02, value 002A | CRC low 39, high 9b
```

T3.5 is 1.75 ms of silence (the end of an RTU `frame`), on the `RS-485` bus, and T1.5 is 860 us (the largest gap inside a frame). A good reply can arrive in two or three parts with pauses of 300 to 600 us.

**Exception reply PDUs** have the function code with bit `0x80` set, then one byte code (in hex bytes `0b` is the low byte of `0x0B`):

| Code | Name | When the gateway sends it |
|---|---|---|
| `0x0B` | gateway target device failed to respond | a `silent`, `absent` or broken reply: 200 to 500 ms after the request left the bus, or within 500 ms of a broken reply's request |
| `0x0A` | gateway path unavailable | reserved unit ids 248 to 255 at once, within 100 ms, never on the bus (R21) |
| `0x06` | server device busy | a pipeline request that finds the queue full, at once within 100 ms, never on the bus (R18) |
| `0x04` | server device failure | not the answer to a dead unit here: a gateway that sends `0x04` for a timeout fails `no-answer`; a device may return it and you forward it unchanged |
| `0x01`, `0x02` | illegal function, illegal data address | sent by a device and forwarded unchanged (R8) |

## 3. Rules R15 to R22 (new at level 2)

The level 1 rules R1 to R14 still hold in every run. Each new rule is listed with the check that judges it; the numbers are the limits you must meet.

| Rule | The rule in your gateway | Limit | Check |
|---|---|---|---|
| R15 | A reply that arrives after its timeout is never given to a later request; `flush` stale receive bytes before sending a new request. | exact | `late-reply` |
| R16 | A client that stops in the middle of a request does not hold up the other; its request is served when completed. | other client within 250 ms; stall 1 to 3 s | `stalled-client` |
| R17 | After a client closes, also in the middle of a request, a new connection is accepted and gets no old answer; 8 close and reconnect `cycles` in a run. | accepted within 500 ms | `reconnect` |
| R18 | Up to 8 requests sent back to back are each answered: with their reply, or at once with exception `0x06`; per client they reach the bus in the order sent. | `0x06` within 100 ms; at least 4 of the 8 served | `queue` |
| R19 | A `backlog` of one client does not delay the other's request by more than one transaction. | at most 1 of the backlog starts between its arrival and its start | `queue` |
| R20 | A write to unit id 0 is sent as a broadcast, gets no response, and the bus `rests` afterwards. | next request at least 100 ms later | `broadcast` |
| R21 | Unit ids 248 to 255 are answered with exception `0x0A` and do not reach the bus. | within 100 ms | `bad-requests` |
| R22 | An ADU with protocol id not 0 is skipped unanswered; a length of 0, 1 or above 254 closes that connection only. | close within 500 ms | `bad-requests` |

Reference values: response timeout 300 ms, silence before a request 2.5 ms, queue size 4 or 16 (`bounded`; must not drop silently), round robin between the two clients. Times are in microseconds (`us`) or milliseconds (`ms`). A twin `window` gives two requests the same transaction id and function on different units and addresses. A late reply arrives 600 ms after its request, only if the bus stayed quiet; both clients pause 1 s and the same request is then sent again. `stalls` are 3 to 9 bytes followed by a pause of 1 to 3 s. `Pipelined` requests are 4 in one segment twice (`pipe4`) and 8 once (`pipe8`), while the other client sends one in the middle. The eight close and reconnect cycles of `panel` are half mid-request; the two wrong lengths at the end are 300 (`len300`) and 1 (`len1`). A broadcast moves coils on both devices; the other client starts a request 2 ms after it. Reserved `units` are drawn at 48.8 s and 49.3 s. A wrong protocol id (`proto_id`) comes before a good request in the same segment, and the next request after reconnect is `after_reconn`. A broken reply is `bad_crc`, `truncated`, wrong `address` (`wrong_addr`) or wrong `function` (`wrong_func`).

## 4. How you are graded

Your files are compiled for the board; the 78 host cases of `mbap_parse`, `mbap_build`, `crc16_modbus`, `rtu_build`, `rtu_check` and `rtu_rx` run on the host with values drawn per run; then the five machines run for 60 s of simulated time. If the build or host suite is red the run stops there. What the gateway prints is in the report and not graded.

The quick check compiles `mbap.c` and `rtu.c` with the sample tests, no simulation: `bash /workspace/firmware/tests/run.sh`; it costs about one second. The full run is `bash /workspace/scripts/entrypoint.sh`: it builds Zephyr, runs the host suite, the 60 s simulation of five machines, and writes `/workspace/output/results.json` and `/workspace/output/report.html`. It costs about 2.5 to 3 minutes. `CG_SEED=<n>` replays a draw.

The report shows the score, the first failing required check ("Start here") with `expected` (the limit), `actual` (the measured value), `at` (virtual time) and a hint, every check with its weight and verdict, progress beyond the starter (`task`), the logs of the gateway and the other machines, and a void banner when the platform failed (exit 3; the run does not count). The logs (`scada.log`, `panel.log`, `fridge.log`, `rack.log` and `frames.txt`) contain lines such as `CONNECTED`, `CONNFAIL`, `TX`, `RX`, `QUIET`, `CLOSE`, `EOF`, `CLOSED_BY_SERVER`, `NOCLOSE`, `REQ`, `DROPPED`, `COIL`, `STAT` and `END`. A line uses fields such as `n=`, `conn=`, `again=`, `rule=`, `off=`, `delay=`, `act=`, `silence=`, `gap=`, `parts=`, `cut=`, `end=`, `hex=`, `ev=`, `conn=`, `len=`, `adus=`, `rx_bytes=`, `exc01` and `exc02`. Times in the logs are in `us`. The report also prints `caching`, `headers` and `exceptions` in its check rows. The host cases are named after what they test: `crc-0`, `parse-whole-N`, `parse-short-N`, `build-N`, `rtubuild-N`, `check-good-N`, `check-bad-crc`, `rx-empty`, `rx-paused-N` and `rx-two-frames`. The checks print the plan's own event names: `late_repeat` is the request repeated after a late reply, `pipe_other` is the other client's request beside a pipeline, and `bcast_follow` is the other client's request after a broadcast.

| Check | Requirements | Passes when |
|---|---|---|
| `build` | - | the firmware compiles |
| `native-tests` | - | all 78 host cases return the right raw values |
| `trusted-inputs` | - | your build left the grader's files unchanged |
| `run-completes` | - | the simulation reached the end of its plan and every machine logged its END line |
| `two-clients`, `mbap`, `rtu-request`, `bus-timing`, `replies`, `no-answer`, `broken-reply`, `own-answer` | R1 to R14 | all level 1 checks, judged now over the whole 60 s plan |
| `late-reply` | R15 | the `late_repeat` request gets its own new reply, never the stale late one |
| `stalled-client` | R16 | the other client's request is answered within 250 ms during each stall |
| `reconnect` | R17 | 8 close and reconnect cycles, each CONNECTED within 500 ms, no old answer on a new connection |
| `queue` | R18, R19 | every pipelined ADU answered (a `0x06` within 100 ms), order kept, at most 1 backlog REQ ahead of the other client |
| `broadcast` | R20 | one bus frame per broadcast, no response, both devices hear it, next bus frame at least 100 ms later |
| `bad-requests` | R21, R22 | reserved units answer `0x0A` within 100 ms off the bus, wrong protocol skipped, wrong length closes only that connection |

Checks need at least one positive fact: a silent gateway fails every run check; a wanted state that never `happened` fails with that reason. The 15 run checks at level 2 are `two-clients`, `mbap`, `rtu-request`, `bus-timing`, `replies`, `no-answer`, `broken-reply`, `own-answer`, `late-reply`, `stalled-client`, `reconnect`, `queue`, `broadcast` and `bad-requests`; with `build`, `native-tests` and `trusted-inputs` there are 18 rows.

## 5. Reading a failed check

Each failed check in the report has a `hint` and the detail line that follows its id. Five real examples from the level 2 starter and wrong-gateway rows:

- `queue`: `n=241 pipe_other: 2 REQ lines of the other client's pipeline in (42246037, 42344623) (limit 1)`
  The other client's request waited behind two requests of a pipeline, which breaks the round-robin rule R19; look at how the queue chooses its next client.
- `queue`: `n=237 pipe4: never sent: the client was held up`
  The client never sent request 237 because the gateway stopped reading its socket, usually a blocking receive or a stall path; look at the poll loop and the per-client buffers.
- `broadcast`: `n=258 broadcast: the client got a response`
  A write to unit id 0 must get no response and must not wait for one; look for code that answers a broadcast like a normal request.
- `broadcast`: `n=258 broadcast: next bus frame 3000 us after it (limit 95000)`
  The next bus frame followed a broadcast after 3 ms instead of the required bus rest; look for the wait after sending a unit id 0 frame.
- `bad-requests`: `n=260 reserved: response PDU 830b not 830a`
  A reserved unit id got exception `0x0B` instead of `0x0A`; handle unit ids 248 to 255 at parse time before the bus path.

## 6. Glossary

- **Modbus TCP**: the Ethernet side of the gateway; an ADU is a 7-byte MBAP header and a PDU on port 502. `mbap_parse` returns the total ADU length (6 + length), 0 when more bytes are needed, and negative for a length of 0, 1 or above 254; `mbap_build` copies transaction id and unit id, writes protocol id 0 and sets length to n + 1.
- **Modbus RTU**: the serial side of the gateway; a frame is a unit id, a PDU and CRC-16 low byte first on the RS-485 bus. The devices `fridge` and `rack` answer on drawn unit ids, and `scada` and `panel` are the two Ethernet clients.
- **MBAP header**: the 7-byte Modbus TCP header carrying transaction id, protocol id, length and unit id, all big-endian. Its length field counts the unit id byte plus the PDU length.
- **transaction id and protocol id**: the transaction id is the two-byte start of the MBAP header copied into the response, and the protocol id is the two-byte field that is zero for Modbus TCP.
- **unit id**: the one-byte RTU address of a device; 0 is a broadcast, 1 to 247 are devices, and 248 to 255 are reserved and get `0x0A` at once. A twin window gives two requests the same transaction id and function on different units and addresses.
- **PDU**: protocol data unit, the function code and data after the MBAP header or after the unit id, 1 to 253 bytes; the gateway forwards any PDU without interpreting the function code.
- **exception**: a reply whose function code has bit `0x80` set followed by one code; device exceptions `0x01` and `0x02` are forwarded unchanged (R8). The gateway's own codes are `0x0B` (gateway target device failed to respond), `0x0A` (gateway path unavailable) and `0x06` (server device busy), while `0x04` is not its timeout code.
- **CRC-16/MODBUS**: reflected polynomial `0xA001`, start `0xFFFF`, low byte first; over the bytes `010300000001` it is `84 0a` and over `010302002a` it is `39 9b`.
- **T3.5 and T1.5**: T3.5 is 1750 us of silence that ends an RTU frame, and T1.5 is 860 us, the largest gap allowed inside a frame. Silence is the time in us since the previous frame, gap is the largest pause inside one frame, and `end=` is the time of a reply's last byte.
- **split request and buffer**: TCP keeps no message borders, so a request can arrive over two or three segments with pauses of 5 to 50 ms and must be served like a whole one (R3). One receive is not one request, so keep a per-client byte buffer and wait when a read is short or a partial ADU has arrived.
- **pipeline**: a client sending 4 requests (`pipe4`) or 8 requests (`pipe8`) in one TCP segment, while `pipe_other` is the other client's request 10 to 60 ms in. Pipelines are served in order per client without starving the other.
- **late reply and stale reply**: a late reply arrives 600 ms after its request if the bus stayed quiet; the same request is repeated 1.2 s later (`late_repeat`) and must get its own new reply, never the stale late one (R15). Flush stale receive bytes before sending a new request.
- **stall**: a client sends 3 to 9 bytes and then pauses 1 to 3 s; the other client must be answered within 250 ms meanwhile, and the stalled request is served once complete (R16).
- **reconnect and close**: 8 close and reconnect cycles of `panel` per run, half with half a request; each close is followed by a connection within 500 ms, and a new connection gets no old answer (R17). Free the socket, slot, buffer and queue on close.
- **queue and round robin**: a bounded queue per client of size 4 or 16; a request that finds it full is answered at once `0x06` within 100 ms and never goes on the bus. Round robin between the two clients means at most 1 of the other client's backlog starts ahead of a request (R19), and at least 4 of the 8 pipeline ADUs must be served with their own reply.
- **broadcast**: a write to unit id 0 goes on the bus once, gets no reply, and the client gets no response while its log records `QUIET` with `rx_bytes=0`. Both devices see it, and the next bus frame is at least 100 ms later (R20).
- **reserved unit**: a unit id from 248 to 255; its request is answered with exception `0x0A` within 100 ms and never reaches the bus (R21). Wrong protocol ids (`proto_id`) are skipped unanswered, wrong lengths of 300 (`len300`) or 1 (`len1`) close only that connection within 500 ms, and the next request after reconnect is `after_reconn`.
- **broken reply**: a reply with bad CRC (`bad_crc`), cut short (`truncated`), another unit address (`wrong_addr`) or another function (`wrong_func`); it is never forwarded, and the client gets `0x0B` within 500 ms (R10). Silence or absence also gets `0x0B` in 200 to 500 ms, while the other client is answered within 1.2 s.
- **reply latency and owned answer**: reply latency is the time from the device's last byte to the client's receive, with a limit of 50 ms. Each request gets one response on its own connection with its own device's PDU and one bus frame, with no cache and no retry (R12, R13).
- **host suite**: the 78 host cases named `crc-0` to `crc-256` and `crc-rN`, `parse-whole-N`, `parse-short-N` and `parse-length-*`, `build-N`, `rtubuild-N`, `check-good-N` and `check-bad-*`, and `rx-empty`, `rx-whole-N`, `rx-paused-N` and `rx-two-frames`. A good case returns the expected value and a bad case must return a negative number or be refused.
- **report and check**: a check id such as `late-reply`, `stalled-client`, `reconnect`, `queue`, `broadcast`, `bad-requests` or `build` is one row of the report with `expected`, `actual`, `got`, `passed` or `failed`, `verdict` `pass`, `fail` or `void`, and a `hint`. A void run has `void: true` and does not count.
- **log lines and wanted state**: `scada.log` and `panel.log` have `CONNECTED`, `CONNFAIL`, `TX`, `RX`, `QUIET`, `CLOSE`, `EOF`, `CLOSED_BY_SERVER`, `NOCLOSE`, `STAT` and `END` lines; `fridge.log` and `rack.log` have `REQ`, `TX`, `DROPPED`, `COIL`, `STAT` and `END`; `frames.txt` holds every Ethernet frame. A wanted state is a fact a check must have seen, and `wanted state never happened` names the missing one.