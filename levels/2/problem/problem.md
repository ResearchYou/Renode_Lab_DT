# ColdGate, level 2: a gateway that survives its clients
The cold-room gateway of level 1 has been in service for a month. The SCADA (Supervisory Control and Data Acquisition) system and the panel on the office Ethernet now share the dispatcher's network with other tools: clients stall in the middle of a request, send eight requests in one TCP segment, close and reconnect, and send writes to unit id 0. The gateway must still keep one transaction at a time on the RS-485 bus, every answer to its own asker, and the bus quiet when the standard says so.
## 1. What you start from and what is new
The five machines are your gateway, the clients `scada` and `panel`, and the devices `fridge` and `rack`; unit ids are drawn per run. Each client has its own connection, receive buffer and queue; both connections are polled together, because a blocking receive on one client would hold up the other. You start from a finished level 1: `mbap_parse`, `mbap_build`, `crc16_modbus`, `rtu_build`, `rtu_rx_byte`, `rtu_rx_done`, `rtu_check`, `transact`, `answer_exception` and the two-client polling loop work and pass R1 to R14. **New is the work marked TODO 12 to TODO 16 in `gateway.c`:** a bounded queue per client with `0x06` when full, stall and close handling, broadcasts on unit id 0, reserved units, and wrong lengths and protocol ids.

The level 2 starter is the level 1 solution: the four files in `firmware/src/` run the two-client poll loop, the reply receiver and the exception path unchanged, and the five TODO comments mark where level 2's work goes. The given files (`firmware/include/`, `main.c`, `rs485.c`, `prj.conf`, `app.overlay`, `CMakeLists.txt`, `firmware/tests/`) are as in level 1 and are replaced by the grader's copies before the build. You write `gateway.c` (and `rtu_rx.h`, `mbap.c`, `rtu.c` if you change them); you may add files to `src/`. The gateway forwards any PDU without interpreting its function code.

| File | Function | TODO | What is new |
|---|---|---:|---|
| `gateway.c` | queue: `q_push`, `q_next`, round robin | TODO 12 | bounded queue per client (size 4 or 16); answer `0x06` at once when full; round robin between clients |
| `gateway.c` | stall and close handling | TODO 13 | keep polling both during a stall; free socket, slot, buffer and queue on close; accept the next connection; flush a late reply before a new request |
| `gateway.c` | broadcast | TODO 14 | unit id 0 goes on the bus once, no reply is awaited or sent, and the bus rests 100 ms |
| `gateway.c` | reserved units | TODO 15 | unit ids 248 to 255 answer `0x0A` at once and never reach the bus |
| `gateway.c` | wrong lengths, protocol id | TODO 16 | length 0, 1 or above 254 closes only that connection; protocol id not 0 is skipped unanswered |
What already works in the starter (R1 to R14): two clients connected at once within 500 ms; MBAP (Modbus Application Protocol) header copied exactly; split requests served; one bus frame per request with the right unit id, PDU and CRC; silence 2.0 ms before a request and no gap over 860 us inside it; a reply taken whole despite pauses of 300 to 600 us and forwarded within 50 ms; device exceptions forwarded unchanged; a dead unit answered `0x0B` in 200 to 500 ms while the other client is answered within 1.2 s; a broken reply answered `0x0B` within 500 ms; one transaction outstanding; one response per request with its own device's data; nothing unasked on the bus and no cache or retry. The starter fails `queue`, `broadcast` and `bad-requests`, and passes the other twelve checks (15 of the 18 with `build`, `native-tests` and `trusted-inputs`).
## 2. The wire
All numbers are big-endian in Modbus TCP; the RTU (Remote Terminal Unit) CRC is the exception, sent low byte first. References: MB-AP (Modbus Application Protocol V1.1b3), MB-SL (Modbus over Serial Line V1.02) and MB-TCP (Modbus Messaging on TCP/IP Implementation Guide V1.0b).

**MBAP header** (Modbus TCP), 7 bytes, then the PDU:

| Bytes | Field | Value |
|---|---|---|
| 0-1 | transaction id `tid` | copied from the request into the response |
| 2-3 | protocol id `proto` | 0 |
| 4-5 | length | unit id (1) + PDU length |
| 6 | unit id `unit` | the RTU address; 0 is a broadcast, 248 to 255 are reserved units |
| 7.. | PDU | 1 to 253 bytes; first byte is the function code |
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
A frame on the RS-485 bus ends after 1.75 ms of silence; T1.5 is 860 us (the largest gap inside a frame) and T3.5 is 2.0 ms (the silence before a request, R5). A good reply can arrive in two or three parts with pauses of 300 to 600 us.

**Exception reply PDUs** have the function code with bit `0x80` set, then one byte code:

| Code | Name | When the gateway sends it |
|---|---|---|
| `0x0B` | gateway target device failed to respond | a silent or absent unit, or a broken reply: 200 to 500 ms after the request left the bus, or within 500 ms of a broken reply's request |
| `0x0A` | gateway path unavailable | reserved unit ids 248 to 255 at once, within 100 ms, never on the bus (R21) |
| `0x06` | server device busy | a pipeline request that finds the queue full, at once within 100 ms, never on the bus (R18) |
| `0x04` | server device failure | not the answer to a dead unit here: a gateway that sends `0x04` for a timeout fails `no-answer`; a device may return it and you forward it unchanged |
| `0x01`, `0x02` | illegal function, illegal data address | sent by a device and forwarded unchanged (R8) |
## 3. Rules R15 to R22 (new at level 2)
The level 1 rules R1 to R14 still hold in every run. Each new rule is listed with the check that judges it; the numbers are the limits you must meet.

| Rule | The rule in your gateway | Limit | Check |
|---|---|---|---|
| R15 | A reply that arrives after its timeout is never given to a later request; throw away stale receive bytes (`rs485_flush`) before sending a new request. | exact | `late-reply` |
| R16 | A client that stops in the middle of a request does not hold up the other; its request is served when completed. | other client within 250 ms; stall 1 to 3 s | `stalled-client` |
| R17 | After a client closes, also in the middle of a request, a new connection is accepted and gets no old answer; 8 close and reconnect cycles in a run. | accepted within 500 ms | `reconnect` |
| R18 | Up to 8 requests sent back to back are each answered: with their reply, or at once with exception `0x06`; per client they reach the bus in the order sent. | `0x06` within 100 ms; at least 4 of the 8 served | `queue` |
| R19 | A backlog of one client does not delay the other's request by more than one transaction. | at most 1 of the backlog starts between its arrival and its start | `queue` |
| R20 | A write to unit id 0 is sent as a broadcast, gets no response, and the bus rests afterwards. | next request at least 100 ms later | `broadcast` |
| R21 | Unit ids 248 to 255 are answered with exception `0x0A` and do not reach the bus. | within 100 ms | `bad-requests` |
| R22 | An ADU (Application Data Unit) with protocol id not 0 is skipped unanswered; a length of 0, 1 or above 254 closes that connection only. | close within 500 ms | `bad-requests` |
Reference values: response timeout 300 ms, silence before a request 2.5 ms, queue size 4 or 16 (bounded; must not drop silently), round robin between the two clients.
## 4. How you are graded
Your files are compiled for the board; the 78 host cases of `mbap_parse`, `mbap_build`, `crc16_modbus`, `rtu_build`, `rtu_check` and `rtu_rx` run on the host with values drawn per run; then the five machines run for 60 s of simulated time. If the build or host suite is red the run stops there. What the gateway prints is in the report and not graded.

The quick check compiles `mbap.c` and `rtu.c` with the sample tests, no simulation: `bash /workspace/firmware/tests/run.sh`; it costs about one second. The full run is `bash /workspace/scripts/entrypoint.sh`: it builds Zephyr, runs the host suite, the 60 s simulation of five machines, and writes `/workspace/output/results.json` and `/workspace/output/report.html`. It costs about 2.5 to 3 minutes. `CG_SEED=<n>` replays a draw.

The report shows the score, the first failing required check ("Start here") with expected (the limit), actual (the measured value), at (virtual time) and a hint, every check with its weight and verdict, progress beyond the starter (task), the logs of the gateway and the other machines, and a void banner when the platform failed (exit 3; the run does not count).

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

A run is stopped and fails when your processor has been busy more than 60 % of the virtual time so far (looked at every tenth of the run). Firmware that sleeps between events stays far below that: the reference is busy about 0.13 % of the time. A run may use 620 s of processor time of the emulator (the reference has needed up to 207 s). A run stopped at this limit fails when your firmware used it up: no look was reached (some loops that never sleep slow the emulation that much), your processor was found busy for more than half of the time, or the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably busy, so run it again. A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address.

Checks need at least one positive fact: a silent gateway fails every run check. Some checks need to have seen a situation at least once, for example a split request that was answered. If the run never got there, the check fails and its detail line says `wanted state never happened` with the name of the situation. The 15 run checks at level 2 are `run-completes`, `two-clients`, `mbap`, `rtu-request`, `bus-timing`, `replies`, `no-answer`, `broken-reply`, `own-answer`, `late-reply`, `stalled-client`, `reconnect`, `queue`, `broadcast` and `bad-requests`; with `build`, `native-tests` and `trusted-inputs` there are 18 rows.
### Fields of a log line
| Field | In | Meaning |
|---|---|---|
| `n=` | client TX and RX lines, device RX lines | On client lines, the number of the request in the run's plan; on a device RX line, the number of bytes in the frame. |
| `ev=` | client TX, RX, QUIET, CLOSE, CLOSED_BY_SERVER and NOCLOSE lines | The kind of the request in the run's plan. |
| `conn=` | client CONNECTED, CONNFAIL, TX, RX, QUIET, CLOSE, CLOSED_BY_SERVER, NOCLOSE and EOF lines | The number of the connection, counted from 1. |
| `again=` | client RX lines | 1 when this request had already been answered, 0 otherwise. |
| `txn=`, `rule=` | device REQ, TX, DROPPED and NOREPLY lines | The transaction id of the request and the number of the request in the run's plan. |
| `off=` | device REQ lines | The offset in bytes inside the received frame where the request begins. |
| `delay=` | device REQ lines | The reply delay in milliseconds drawn for the request. |
| `act=` | device REQ and TX lines | What the device does: normal, silent, bad_crc, truncated, wrong_addr, wrong_func or late. |
| `silence=` | device RX and REQ lines | The time in microseconds since the previous frame on the bus, or -1 for the first. |
| `gap=` | device RX and TX lines | The largest pause in microseconds inside the frame. |
| `parts=`, `cut=` | device TX lines | The number of parts in which the reply was sent and the byte positions where it was cut, 0,0 when whole. |
| `end=` | device RX and TX lines | The time in microseconds of the frame's last byte. |
| `hex=` | client TX and RX lines, device RX and TX lines | The raw bytes of the frame or ADU, in hex. |
| `len=` | client RX and RXBAD lines | The length in bytes of the ADU received. |
| `adus=` | client TX lines | The number of ADUs carried in that send. |
| `rx_bytes=` | client QUIET lines | The number of bytes received while waiting for a reply that must not come. |
### Kinds of request in a run
The word that follows `n=<number>` in a detail line is the kind of that request in the run's plan. The kinds of level 1 occur too; these are the ones new at level 2.

| Kind | What the client or the device does |
|---|---|
| `late` | 2 requests (one from each client) get the device's reply 600 ms after the request, only if the bus stayed quiet, while the gateway times out at 300 ms and answers exception 0x0B. |
| `late_repeat` | 2 requests repeat the same request 1.2 s later and must get their own new reply with a reply delay of 5 to 40 ms, never the stale late one. |
| `stall` | 3 requests between 36 and 42 s are cut after 3 to 9 bytes and paused for 1 to 3 s (the three pauses total at most 5.2 s), while the other client is answered within 250 ms with reply delays of 5 to 40 ms. |
| `pipe4` | 2 pipelines of 4 requests each are sent in one TCP segment with reply delays of 20 to 40 ms; every request gets its own reply or exception 0x06 within 100 ms, and at least 4 of the 4 get their own reply. |
| `pipe8` | 1 pipeline of 8 requests is sent in one TCP segment with reply delays of 20 to 40 ms; every request gets its own reply or exception 0x06 within 100 ms, and at least 4 of the 8 get their own reply. |
| `pipe_other` | 3 requests from the other client, 10 to 60 ms after the start of a pipeline, have reply delays of 5 to 40 ms; at most one request of the pipeline may start on the bus between its arrival and its own start. |
| `broadcast` | 2 writes of 8 to 15 coils to unit id 0; both devices hear it, the client gets no response, and the next bus frame must wait at least 100 ms. |
| `bcast_follow` | 2 read-backs of the coils just written are sent by the other client 2 ms after a broadcast with a reply delay of 5 to 40 ms; the bus must have rested 100 ms before it. |
| `reserved` | 2 requests to reserved unit ids 248 to 255, one from each client, get exception 0x0A within 100 ms and never reach the bus. |
| `reconn_half` | 4 of the 8 reconnect cycles of the panel send only part of a request, wait 20 ms, close and reconnect, and the next request follows 50 ms after the close with a reply delay of 5 to 40 ms. |
| `reconn_bus` | 2 reconnect cycles send a whole request whose reply is delayed 100 to 150 ms, hold 30 ms, close and reconnect, and the next request follows 50 ms after the close with a reply delay of 5 to 40 ms. |
| `reconn_clean` | 2 reconnect cycles close an idle connection after 20 ms and reconnect, and the next request follows 50 ms after the close with a reply delay of 5 to 40 ms. |
| `after_reconn` | 10 requests follow a reconnect, one 50 ms after each of the 8 reconnect cycles and one 520 ms after each of the 2 bad-length closes, with reply delays of 5 to 40 ms, and must get their own reply. |
| `proto_id` | 2 pairs at 58 s and 58.15 s where the panel sends a request with protocol id 1 before a good request in the same TCP segment; the wrong one is skipped unanswered and the good one gets its reply with a delay of 5 to 20 ms. |
| `len300` | 1 request at 58.4 s with MBAP length 300 closes only that connection within 500 ms, followed 520 ms later by an after_reconn request. |
| `len1` | 1 request at 59.1 s with MBAP length 1 closes only that connection within 500 ms, followed 520 ms later by an after_reconn request. |
## 5. Reading a failed check
Each failed check in the report has a hint and the detail line that follows its id. Five real examples from the level 2 starter and wrong-gateway rows:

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
- **T3.5 and T1.5**: 3.5 and 1.5 character times of MB-SL, which are 2.0 ms and 860 us on the 19200 8E1 line: the silence before a request and the largest gap allowed inside a frame; a receiver ends a frame after 1750 us of silence. Silence is the time in us since the previous frame, gap is the largest pause inside one frame, and `end=` is the time of a reply's last byte.
- **split request and buffer**: TCP keeps no message borders, so a request can arrive over two or three segments with pauses of 5 to 50 ms and must be served like a whole one (R3). One receive is not one request, so keep a per-client byte buffer and wait when a read is short or a partial ADU has arrived.
- **pipeline**: a client sending 4 requests (`pipe4`) or 8 requests (`pipe8`) in one TCP segment, while `pipe_other` is the other client's request 10 to 60 ms in. Pipelines are served in order per client without starving the other.
- **late reply and stale reply**: a late reply arrives 600 ms after its request if the bus stayed quiet; the same request is repeated 1.2 s later (`late_repeat`) and must get its own new reply, never the stale late one (R15). Flush stale receive bytes before sending a new request.
- **stall**: a client sends 3 to 9 bytes and then pauses 1 to 3 s; the other client must be answered within 250 ms meanwhile, and the stalled request is served once complete (R16).
- **reconnect and close**: 8 close and reconnect cycles of `panel` per run, half with half a request; each close is followed by a connection within 500 ms, and a new connection gets no old answer (R17). Free the socket, slot, buffer and queue on close.
- **queue and round robin**: a bounded queue per client of size 4 or 16; a request that finds it full is answered at once `0x06` within 100 ms and never goes on the bus. Round robin between the two clients means at most 1 of the other client's backlog starts ahead of a request (R19), and at least 4 of the 8 pipeline ADUs must be served with their own reply.
- **broadcast**: a write to unit id 0 goes on the bus once, gets no reply, and the client gets no response while its log records `QUIET` with `rx_bytes=0`. Both devices see it, and the next bus frame is at least 100 ms later (R20).
- **reserved unit**: a unit id from 248 to 255; its request is answered with exception `0x0A` within 100 ms and never reaches the bus (R21).
- **broken reply**: a reply with bad CRC (`bad_crc`), cut short (`truncated`), another unit address (`wrong_addr`) or another function (`wrong_func`); it is never forwarded, and the client gets `0x0B` within 500 ms (R10). Silence or absence also gets `0x0B` in 200 to 500 ms, while the other client is answered within 1.2 s.
- **reply latency and owned answer**: reply latency is the time from the device's last byte to the client's receive, with a limit of 50 ms. Each request gets one response on its own connection with its own device's PDU and one bus frame, with no cache and no retry (R12, R13).
- **host suite**: the 78 host cases named `crc-0` to `crc-256` and `crc-rN`, `parse-whole-N`, `parse-short-N` and `parse-length-*`, `build-N`, `rtubuild-N`, `check-good-N` and `check-bad-*`, and `rx-empty`, `rx-whole-N`, `rx-paused-N` and `rx-two-frames`. A good case returns the expected value and a bad case must return a negative number or be refused.
