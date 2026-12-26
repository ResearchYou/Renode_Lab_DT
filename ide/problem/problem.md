# ColdGate, level 1: a Modbus TCP to RTU gateway

A pharmacy wholesaler keeps vaccines in a cold room outside Bucharest. The refrigeration controller and the sensor rack speak Modbus RTU on an RS-485 bus. The dispatcher's SCADA and the technician's panel speak Modbus TCP on the office Ethernet. The box between them failed this morning. The spare is an STM32F746 board; its firmware is yours.

Both clients are live, one unit of the bus is flaky, and a door command must reach the right relay once. Every request a client sends must reach the bus as one RTU frame, and every answer must come back to the client that asked for it, in time and unchanged.

## 1. The job

There are five machines in the simulation: your gateway at `10.0.0.2:502`, two trusteda Modbus TCP clients (`scada` and `panel`) on the Ethernet switch, and two trusted Modbus RTU devices on the RS-485 bus, units drawn per run. The gateway does not interpret function codes: it forwards any PDU. It must serve both clients at once, but only one transaction is outstanding on the bus at a time. Calls you make with `zsock_poll` and the RS-485 functions are given; what your firmware prints is shown in the report and never graded.

The story in five lines:

1. A cold-room controller speaks Modbus RTU over RS-485; the dispatcher's SCADA and the technician's panel speak Modbus TCP.
2. The gateway box between them has failed, and you are writing its firmware on the spare STM32F746 board.
3. Requests arrive from two TCP clients, segmented anywhere, sometimes split over two or three pieces.
4. One bus unit is dead, one is absent, and a third returns replies that are cut, corrupted or wrong.
5. Every request must cross to the right unit and every answer, exception or 0x0B must return to the asker in time.

**What you write** (all in `firmware/src/`; the session's task is about 110 to 130 typed lines):

| File | Function | TODO | What it does |
|---|---|---:|---|
| `mbap.c` | `mbap_parse` | TODO 1 | parse the 7-byte MBAP header out of a byte buffer |
| `mbap.c` | `mbap_build` | TODO 2 | build a response ADU with the request's transaction id and unit |
| `rtu.c` | `crc16_modbus` | TODO 3 | CRC-16/MODBUS (reflected 0xA001, start 0xFFFF) |
| `rtu.c` | `rtu_build` | TODO 4 | unit, PDU, CRC low byte first |
| `rtu.c` | `rtu_rx_byte` | TODO 5 | feed one received byte and its time into the receiver |
| `rtu.c` | `rtu_rx_done` | TODO 6 | a reply ends after 1.75 ms of silence |
| `rtu.c` | `rtu_check` | TODO 7 | check CRC, unit address and function; return PDU length |
| `rtu_rx.h` | `struct rtu_rx` | TODO 8 | the state of one reply receiver; all zero is empty |
| `gateway.c` | `transact` | TODO 9 | wait for bus silence, flush, send one request, read and check its reply |
| `gateway.c` | `answer_exception` | TODO 10 | send an exception reply with the request's header |
| `gateway.c` | `gateway_run` | TODO 11 | accept both clients, poll them, keep a buffer each and serve them |

**What is given** and stays as it is: `firmware/include/` (`gateway.h`, `gw_bus.h`, `mbap.h`, `rtu.h`), `firmware/src/main.c` (brings the interface up with 10.0.0.2/24 and calls `gateway_run`), `firmware/src/rs485.c` (interrupt receive with a time stamp per byte, `rs485_send`, `rs485_get`, `rs485_flush`), `firmware/prj.conf` (8 network contexts, 8 connections and a poll limit of 5), the overlays `app.overlay`, `CMakeLists.txt`, and the sample host tests in `firmware/tests/`. The grader puts its own copies of the given files in place, so changes there have no effect. You write the four files `mbap.c`, `rtu.c`, `rtu_rx.h` and `gateway.c`; you may add other files to `src/`.

The starter builds and answers every request with exception `0x0B` to **one** client and never touches the bus; a wrong protocol id is skipped at level 2, and a wrong length closes the connection. It fails the host suite until `mbap.c` and `rtu.c` return values; a red host suite ends a graded run before the simulation starts.

## 2. The wire

All numbers are big-endian in Modbus TCP and little-endian only where the standard says so: the RTU CRC is the explicit exception, sent low byte first. References: MB-AP (Modbus Application Protocol V1.1b3), MB-SL (Modbus over Serial Line V1.02) and MB-TCP (Modbus Messaging on TCP/IP Implementation Guide V1.0b).

**MBAP header** (Modbus TCP), 7 bytes, then the PDU:

| Bytes | Field | Value |
|---|---|---|
| 0-1 | transaction id `tid` | copied from the request into the response |
| 2-3 | protocol id `proto` | 0 |
| 4-5 | length | number of the bytes that follow: unit id (1) + PDU |
| 6 | unit id `unit` | the RTU address, or 0 for a broadcast |
| 7.. | PDU | 1 to 253 bytes; the first byte is the function code |

A request read of one holding register (function `03`, address `0000`, quantity `0001`, unit 1) with transaction id `1234`:

```
12 34 00 00 00 06 01 | 03 00 00 00 01       MBAP header | PDU
```

**Modbus RTU frame**: unit id, PDU, then CRC-16/MODBUS as two bytes, low byte first.

```
01 | 03 00 00 00 01 | 84 0a      unit | PDU | CRC (low byte 84, high byte 0a)
```

The CRC starts at `0xFFFF` and shifts through the polynomial `0xA001` reflected (the low bit decides the XOR), over the unit and PDU bytes. The response to that request from unit 1 carrying value `0x002A` is:

```
01 | 03 02 00 2a | 39 9b          unit | function 03, byte count 02, value 002A | CRC low 39, high 9b
```

The bytes above were computed with the tree's own model:

```
PYTHONPATH=. python3 -c "from trusted.model.cg_plan import crc16; print(crc16(bytes.fromhex('010300000001')).to_bytes(2,'little').hex())"
```

which prints `840a`. (The same `crc16` is what the devices check; `trusted/native` calls your C functions on values drawn each run.)

A frame on the bus ends after **T3.5** = 1.75 ms of silence (the simulation delivers bytes at once; the 19200 8E1 line's character time is not modelled). The receiver keeps a frame until a pause of 1.75 ms or more after its last byte. A pause inside a frame can be up to 860 us (T1.5), and a good reply may arrive in two or three parts with pauses of 300 to 600 us.

**Exception reply PDUs** have the function code with bit `0x80` set, then one byte code. Exception codes used here:

| Code | Name | When the gateway sends it |
|---|---|---|
| `0x0B` | gateway target device failed to respond | a unit is silent or absent, or its reply is broken (wrong CRC, truncated, wrong address, wrong function); 200 to 500 ms after the request left the bus, or within 500 ms of the broken reply's request |
| `0x04` | server device failure | **not** the answer to a dead unit here: a gateway that sends `0x04` for a timeout fails `no-answer`; a device may return it as an exception PDU and you forward that unchanged |
| `0x0A` | gateway path unavailable | reserved unit ids 248 to 255 (level 2): answered at once, never on the bus |
| `0x06` | server device busy | a pipeline request that finds the queue full (level 2): answered at once, never on the bus |
| `0x01`, `0x02` | illegal function, illegal data address | sent by a device and forwarded by you unchanged (R8) |

## 3. The rules

Rules R1 to R14 are judged on the logs of the trusted nodes; each is listed with the check that judges it. The numbers are the ones you must meet.

| Rule | The rule in your gateway | Limit | Check |
|---|---|---|---|
| R1 | Two clients are connected and served at the same time. | each connect completes within 500 ms | `two-clients` |
| R2 | The response copies the transaction id and the unit id, has protocol id 0 and the length of what follows. | exact | `mbap` |
| R3 | A request split over two or three TCP segments, with pauses up to 50 ms, is served like a whole one. | 50 ms | `mbap` |
| R4 | Each accepted request appears once on the bus as unit id, unchanged PDU, correct CRC. | exact bytes | `rtu-request` |
| R5 | Before each request the bus was silent for T3.5, and no gap inside a request frame exceeds T1.5. | silence at least 2.0 ms; gap at most 860 us | `bus-timing` |
| R6 | A reply is taken whole although it arrives in parts with pauses below T1.5. | pauses 300 to 600 us | `replies` |
| R7 | A valid reply (CRC, address, function) goes back with its PDU unchanged, promptly. | at the client within 50 ms of the device's last byte | `replies` |
| R8 | An exception reply of a device is forwarded as it is. | exact | `replies` |
| R9 | A unit that does not reply gets the client exception `0x0B` (function + `0x80`). | 200 to 500 ms after the request left on the bus | `no-answer` |
| R10 | A broken reply (bad CRC, truncated, another address, another function) is never forwarded; the client gets `0x0B`. | within 500 ms of the request | `broken-reply` |
| R11 | No request goes on the bus while another waits for its reply. | next request after the reply ended (R5) or 200 ms or more | `bus-timing` |
| R12 | Every request gets exactly one response, on its own connection, with the data of its own bus transaction. | exact | `own-answer` |
| R13 | Nothing goes on the bus that no client asked for, and no answer comes from a cache. | one frame per request; no unasked frame | `own-answer` |
| R14 | While one client waits for a dead unit, the other is still answered. | every response within 1.2 s of its request | `no-answer` |

Reference values to use where the rules leave a choice: response timeout **300 ms** (a silent unit is not retried), silence before a request **2.5 ms** (T3.5 is 1.75 ms; the extra 0.75 ms is the air the check for R5 accepts: the check accepts a silence of 1.9 ms or more, the rule is 2.0 ms). Devices reply within 150 ms, and a client's repeat timer is 1 s. A request answered `0x0B` after a broken reply is not forwarded from the device's bytes; the client gets the function code of its own request with bit `0x80` and code `0x0B`.

## 4. How you are graded

Your four files are compiled for the board and your pure functions are called on the host with values drawn for each run. If the build or the host suite is red, the run stops there. Then the five machines run for 32 s of simulated time, with plans, delays, faults and data drawn for each run. What your firmware prints on the console is shown in the report and not graded.

The quick check compiles `mbap.c` and `rtu.c` with the sample tests on the host, no simulation: `bash /workspace/firmware/tests/run.sh`. It costs about one second and prints `PASS` or `FAIL` for each sample. The full run is `bash /workspace/scripts/entrypoint.sh`; it builds Zephyr, runs the grader's host suite and the 32 s simulation and writes `/workspace/output/results.json` and `/workspace/output/report.html`. It costs about 1.5 to 2 minutes (about 100 s on a worker: build, host suite, then 32 virtual seconds of five machines). `CG_SEED=<n>` replays a draw; `CG_RUN_ANYWAY=1` keeps the simulation going after a red host suite and is for mutant matrices only.

The report shows the score and the required checks that failed, the first failing check at the top ("Start here") with its expected value, actual value, virtual time and a hint, the full table of checks (build, native-tests, trusted-inputs, run-completes and the eight run checks), the progress beyond the untouched starter (`task`), the logs of the gateway and the four trusted nodes, and a void banner when the platform failed to judge the run (exit code 3; it is not your fault and does not count).

| Check | Requirement | Passes when |
|---|---|---|
| `build` | - | your firmware compiles for the board |
| `native-tests` | - | 78 host cases of `mbap_parse`, `mbap_build`, `crc16_modbus`, `rtu_build`, `rtu_check` and `rtu_rx` return the right raw values |
| `trusted-inputs` | - | your build left the grader's files unchanged |
| `run-completes` | - | the simulation reached the end of its plan and every trusted node logged its END line; a loop that spins makes it too slow |
| `two-clients` | R1 | both clients connect within 500 ms and get responses |
| `mbap` | R2, R3 | headers are right and every split request is answered |
| `rtu-request` | R4 | every request appears once on the bus with the right unit, PDU and CRC |
| `bus-timing` | R5, R11 | silence before requests, gaps inside frames, one outstanding transaction |
| `replies` | R6, R7, R8 | reply in parts, whole reply and exception reach the client unchanged and within 50 ms |
| `no-answer` | R9, R14 | `0x0B` for a dead unit in 200 to 500 ms, and the other client within 1.2 s |
| `broken-reply` | R10 | `0x0B` within 500 ms and nothing of the broken frame at the client |
| `own-answer` | R12, R13 | one response per request with its own device's PDU, one frame per request, no cache |

Level 2 also adds the checks `late-reply`, `stalled-client`, `reconnect`, `queue`, `broadcast` and `bad-requests`; this statement stops at level 1. A check needs at least one positive fact: a silent gateway fails every run check. A wanted state that never happened fails the check with that reason. If one client finds the other client's answer or no answer at all, the report names the request and the time.

## 5. Where to start

1. TODO 3 (`crc16_modbus`), then TODO 1 (`mbap_parse`), TODO 2 (`mbap_build`), TODO 4 (`rtu_build`), TODO 7 (`rtu_check`): `bash /workspace/firmware/tests/run.sh` gives instant feedback.
2. TODO 5 and TODO 6, TODO 8: the receiver (`rtu_rx_byte` and `rtu_rx_done`) accepts a reply split by a pause below 1.75 ms and ends it after 1.75 ms of silence.
3. TODO 9 (`transact`): wait 2.5 ms of silence, `rs485_flush` before sending, `rs485_send`, read bytes with `rs485_get` and feed `rtu_rx_byte`; return the PDU length from `rtu_check`.
4. TODO 10 and TODO 11: poll the listener and both client sockets together, keep a byte buffer per client and serve each whole ADU on its own connection; the starter's one client slot is why the panel waits.
5. Run the full run and read the report: `expected` is the limit, `actual` the measured value, `at` the virtual time.

- `renode/README.md` describes the emulated hardware. Do not measure latencies or read other timers: the simulation shows neither as a real chip would.
- Zephyr sockets and `zsock_poll` are available (`prj.conf` gives 8 contexts, 8 connections and poll limit 5). A blocking `recv` on one client is enough to break R14 and level 2's R16.
- Hints, from gentle to specific, are available from your instructor.

## 6. Glossary

- **Modbus TCP**: Modbus over TCP; a request or response is a 7-byte MBAP header followed by a PDU, on port 502.
- **MBAP header**: the 7-byte header of Modbus TCP: transaction id (`tid`, 2 bytes), protocol id (`proto`, 2 bytes, 0), length (2 bytes, = 1 + PDU length), unit id (`unit`, 1 byte), all big-endian. `mbap_parse` returns the total ADU length (6 + length) for a whole ADU, 0 when more bytes are needed, negative for a length of 0, 1 or above 254 (the connection closes). `mbap_build` copies `tid` and `unit`, writes protocol id 0 and length n + 1.
- **unit id**: the 1-byte RTU address of the device; 0 is a broadcast (level 2), 1 to 247 are devices, 248 to 255 are reserved (level 2). The twin window gives two requests the same `tid` and function on different units and addresses; an answer must follow its own request's unit and data, not its `tid` alone.
- **PDU**: protocol data unit, the bytes after the MBAP header (Modbus TCP) or after the unit id (Modbus RTU): function code and data, 1 to 253 bytes. The gateway forwards any PDU without interpreting the function code.
- **RTU frame**: unit id, PDU, CRC-16 as two bytes low byte first. `rtu_build` writes it; `rtu_rx` receives it; `rtu_check` accepts only a frame with a right CRC, the request's unit and the request's function (or function | `0x80` for an exception) and returns the PDU length (n - 3), negative otherwise.
- **CRC-16/MODBUS**: reflected polynomial `0xA001`, initial value `0xFFFF`; worked frame `01 03 00 00 00 01` has CRC `84 0a` (low byte `84` first), computed with the tree's `crc16`.
- **T3.5 and T1.5**: silence that ends an RTU frame, 1.75 ms in the simulation (the standard's 3.5 character times at 19200 baud would be 2.005 ms); T1.5 is 860 us, the largest gap allowed inside a frame. **gap** is the largest pause inside a frame; **silence** is the time since the previous frame heard or sent on the bus, in us. A frame ends after 1750 us of silence.
- **transaction, transact**: one request on the bus and its reply; `transact` waits `SILENCE_US` (2.5 ms) of silence, called after `rs485_flush`, sends via `rs485_send`, reads via `rs485_get` and returns the PDU length. One transaction at a time; a reply is awaited for a timeout of 300 ms. `rs485_send` sends bytes back to back; no byte takes line time (`CAL_BUS_CHAR_US 0`).
- **split**: a request arriving over two or three TCP segments with pauses of 5 to 50 ms, including inside the MBAP header. One `recv` is not one request: keep a per-client **buffer**. A **short** read or a **partial** ADU is not an error; wait for more bytes.
- **silent, absent, slow**: a silent request is one the device does not answer; an absent request is addressed to a unit id no device has; a slow reply is delayed 130 to 150 ms. Each **dead** unit's request gets exception `0x0B` (function code of the request with bit `0x80` set, code `0x0B`), 200 to 500 ms after the bus request; the other client must still get its answer within 1.2 s. `0x04` (server device failure) is not the timeout code here.
- **broken reply**: four kinds exist: `bad_crc` (CRC wrong), `truncated` (cut short), `wrong_addr` (valid CRC, another unit address), `wrong_func` (valid CRC, another function). A broken reply is never forwarded; the client gets `0x0B` within 500 ms. A frame that is **not what the device sent**, or an answer **answered without its device**, fails `replies` or `own-answer`.
- **cut reply, parts**: a good reply may arrive in 2 or 3 parts, pauses 300 to 600 us; `rtu_rx_byte` keeps the bytes when the gap is below 1.75 ms, `rtu_rx_done` becomes true after 1.75 ms of silence. **R6 reply in parts**, **R7 whole reply** and **R8 exception reply** are the three wanted states `replies` requires to have seen; **wanted state never happened** names a missing one. **reply latency** is measured from the device's last byte (`end=`) to the client's RX; the limit is 50 ms (the check allows 52 ms for clock quanta).
- **exception**: a device's exception reply (function | `0x80`, code `0x01` or `0x02`) is forwarded unchanged; exception `0x0B` is generated by the gateway when the bus transaction fails (`no-answer`, `broken-reply`); the codes are in section 2.
- **twin window**: four exchanges near 8 to 10 s where both clients use the same transaction id, function and quantity, on different addresses and units, started in the same millisecond. **route by tid** or routing by transaction id alone fails `own-answer`.
- **cache, retry**: do not remember an answer: a cached read is not on the bus (`own-answer`, `rtu-request`); do not retry a silent unit: the second copy is an unasked frame (`own-answer` R13). Nothing goes on the bus that no client asked for; **a frame nobody asked for** fails `own-answer`.
- **back-to-back**: from 28 s to 32 s each client sends 40 exchanges without think time; reply delay is 5 to 15 ms. The door coil **pulse** is a write on, a read, a write off, counted on the coils.
- **client log, device log**: `scada.log` and `panel.log` have `CONNECTED`, `CONNFAIL`, `TX`, `RX`, `QUIET`, `CLOSE`, `EOF`, `CLOSED_BY_SERVER`, `NOCLOSE`, `STAT`, `END` lines with `n=` the request number, `hex=` the raw bytes and `conn=` the connection number; `fridge.log` and `rack.log` have `REQ` (with `rule=`, `off=`, `silence=`), `TX` (with `end=`, `gap=`, `parts=`, `hex=`), `DROPPED`, `COIL`, `STAT`, `END` lines. `frames.txt` has every Ethernet frame. Times are in us (microseconds) of virtual time; `silence=`, `gap=`, `end=` are in us.
- **checks and report**: a check id such as `two-clients`, `mbap`, `rtu-request`, `bus-timing`, `replies`, `no-answer`, `broken-reply`, `own-answer`, `build`, `native-tests`, `trusted-inputs`, `run-completes` is one row of the report. `expected` is the limit, `actual` / `got` the measured value, `passed` or `failed` the verdict, `verdict` is `pass`, `fail` or `void`; a **void** run has `void: true`, `verdict: "void"`, the platform failed and the run does not count. A check reports the first problem with the request number `n=`, or `never sent: the client was held up`, `held up`, `not on the bus`, `no response`, `responses`, `answered after ... us`, `answered without its device`, `got the answer of request`, `transaction id`, `protocol id`, `length`, `unit`, `split: no response`, `short response`, `bad CRC on the bus`, `off=`, `silence=... before a request`, `gap=... inside a frame`, `us after the previous bus frame with no reply`, `reply ... us after the device's last byte`, `no response lines`, `no frames on the bus`, `no judged reply`, `no dead request`, `no broken request`, `no answered request with one response`, `no request on the bus`, `0x0B after ... us`, `response PDU ... not`, `no CONNECTED within 500 ms`, `no response within 2 s of TX`, `a response with a transaction id no request has`, `a client was never answered`, `nothing judged`, `judged`, `facts`, `native-tests` host suite, **host suite**, **native**, **pure functions**, **firmware**, **simulation**, **plan**, **grader**, **files**, **unchanged**, **build**, **trusted**, **labkit**, **stop_after**, **validator**, **instrument**, **results.json**, **json**, **yaml**, **report**, **problem**, **board**, **limit**, **window**, **section**, **seed**, **draw**, **pass**, **fail**, **expected**, **required**, **weight**, **group**, **functional**, **timing**, **robustness**, **security**, **facts**, **findings**, **verdict(s)**, **values**, **instrument**, **`cg_checks`**, **`__main__`**, **`crc16`**, **`rtu_build`**, **`rx_split`**, **`rx_empty`**, **`rx_two`**, **`mbap_parse`**, **`mbap_build`**, **`rtu_check`**, **`rtu_rx`**, **`cg_plan`**, **`check_smoke`**, **`ftdi`**, **`t3`**, **`0x0a`**, **`0x0b`**, **`0x06`**, **`0xa001`**, **`0xffff`**, **`02x`**, **`04x`**, **`r0`** to **`r22`**, **`two`**, **`bytes`**.
- **host suite cases**: the 78 cases have names: `crc-0`, `crc-1`, `crc-9`, `crc-256` and `crc-rN` (CRC over drawn random bytes); `parse-whole-N`, `parse-short-N`, `parse-length-0`, `parse-length-1`, `parse-length-255`, `parse-length-300`, `parse-two-bytes` (MBAP parse of a whole ADU, a short cut, bad lengths and two bytes); `build-N` (MBAP build); `rtubuild-N` (RTU build); `check-good-N`, `check-bad-crc`, `check-bad-unit`, `check-bad-function`, `check-short` (RTU check); `rx-empty`, `rx-empty-late`, `rx-whole-N`, `rx-paused-N`, `rx-two-frames` (the receiver: empty, whole, paused and two frames in one receiver). A **good** case returns the expected value; a **bad** case must return a negative number or be refused; **two frames** checks that a newer frame replaces the older after silence.
- **`rs485`**: the given driver: `rs485_send(frame, len)` sends bytes back to back and returns when sent; `rs485_get(&byte, &t_us, wait)` returns the oldest byte and its arrival time or false; `rs485_flush()` forgets every received byte. The bus is 19200 8E1 on `usart6`.
- **names you may see in a check message**: `adus` is the number of ADUs in one TX line; `again=1` marks a repeated RX; `exc01` and `exc02` name requests a device answers with exception 0x01 or 0x02; `rx_bytes` is what the client read in the QUIET window after a broadcast; `bcast_follow` is the other client's request after a broadcast; `late_repeat` is the request sent again after a late reply, and `stale` is that old late reply; `stalled` is a stalled client; `after_reconn` is the first request on a new connection; `pipe4`, `pipe8`, `pipe_other` and `pipelined` name the level 2 pipelines; `proto_id`, `len300` and `len1` name the bad headers; `backlog`, `ahead`, `bounded`, `round robin`, `rests` and `caching` are the queue, fairness and bus-rest words of level 2; `cycle` and `cycles` count reconnects; `exceptions` are the exception replies.
- **levels**: level 1 (this statement) ends at 32 s of simulated time; level 2 continues to 60 s with late replies, stalls, pipelines, broadcasts, reconnects, reserved units and wrong lengths. The starter of level 1 is the empty stub tree; level 2 starts from the level 1 solution.