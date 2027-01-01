# ColdGate, level 1: a Modbus TCP to RTU (Remote Terminal Unit) gateway
A pharmacy wholesaler keeps vaccines in a cold room outside Bucharest. The refrigeration controller and the sensor rack speak Modbus RTU on an RS-485 bus, while the dispatcher's SCADA (Supervisory Control and Data Acquisition) system and the technician's panel speak Modbus TCP on the office Ethernet. The box between them failed this morning and the spare is an STM32F746 board whose firmware is yours. Both clients are live, one unit of the bus is flaky, and a door command must reach the right relay once. Every request must reach the bus as one RTU frame, and every answer must return to the client that asked for it, in time and unchanged.
## 1. The job
Five machines run in the simulation: your gateway at `10.0.0.2:502`, two Modbus TCP clients named `scada` and `panel` on the Ethernet switch, and two Modbus RTU devices named `fridge` and `rack` on the RS-485 bus, whose unit ids are drawn per run. The gateway does not interpret function codes: it forwards any PDU. It must serve both clients at once, but only one transaction may be outstanding on the bus at a time. A client is one TCP connection. `zsock_poll` and the three RS-485 functions of `gw_bus.h` (`rs485_send`, `rs485_get`, `rs485_flush`) are given. The poll call is `zsock_poll(fds, nfds, timeout)` over an array of `struct zsock_pollfd` entries (each entry has a socket fd, an events mask with `ZSOCK_POLLIN` for readable data, and revents for the result); the structure, the flag and the function come from `<zephyr/net/socket.h>`, and the board does not define the POSIX `struct pollfd`. What your firmware prints is shown in the report and never graded.

**What you write**, all in `firmware/src/`:

| File | Function | TODO | What it does |
|---|---|---:|---|
| `mbap.c` | `mbap_parse` | TODO 1 | parse the 7-byte MBAP header out of a byte buffer |
| `mbap.c` | `mbap_build` | TODO 2 | build a response ADU with the request's transaction id and unit id |
| `rtu.c` | `crc16_modbus` | TODO 3 | CRC-16/MODBUS: reflected polynomial `0xA001`, start `0xFFFF` |
| `rtu.c` | `rtu_build` | TODO 4 | unit id, PDU, CRC low byte first |
| `rtu.c` | `rtu_rx_byte` | TODO 5 | feed one received byte and its time into the reply receiver |
| `rtu.c` | `rtu_rx_done` | TODO 6 | a reply ends after 1.75 ms of silence |
| `rtu.c` | `rtu_check` | TODO 7 | check CRC, unit id and function; return the PDU length |
| `rtu_rx.h` | `struct rtu_rx` | TODO 8 | the state of one reply receiver; all zero bytes are an empty receiver |
| `gateway.c` | `transact` | TODO 9 | send one request on the bus and read and check its reply |
| `gateway.c` | `answer_exception` | TODO 10 | send an exception reply with the request's header |
| `gateway.c` | `gateway_run` | TODO 11 | accept both clients, poll them, keep a buffer each and serve them |

MBAP: Modbus Application Protocol header; ADU: Application Data Unit.

**What is given** and stays as it is: `firmware/include/` (`gateway.h`, `gw_bus.h`, `mbap.h`, `rtu.h`), `firmware/src/main.c` (brings the interface up with 10.0.0.2/24 and calls `gateway_run`), `firmware/src/rs485.c` (interrupt receive with a time stamp per byte, `rs485_send`, `rs485_get`, `rs485_flush`), `firmware/prj.conf` (8 network contexts, 8 connections and a poll limit of 5), the overlays `app.overlay`, `CMakeLists.txt`, and the sample host tests in `firmware/tests/`. The grader puts its own copies of the given files in place, so changes there have no effect. You write the four files `mbap.c`, `rtu.c`, `rtu_rx.h` and `gateway.c`; you may add other files to `src/`.

The starter accepts one client with a blocking `zsock_accept` and takes one blocking `recv` as one request, answers every request of at least 8 bytes from its one buffer with exception `0x0B`, and never touches the bus. It fails the host suite until `mbap.c` and `rtu.c` return values; a red host suite ends a graded run before the simulation starts.

At level 1 the clients send only unit ids 1 to 247. Unit id 0 (a broadcast) and unit ids 248 to 255 belong to level 2, and so do requests with a wrong length or protocol id: no run of level 1 contains one.
## 2. The wire
All numbers are big-endian in Modbus TCP; the RTU CRC is the exception, sent low byte first. References: MB-AP (Modbus Application Protocol V1.1b3), MB-SL (Modbus over Serial Line V1.02) and MB-TCP (Modbus Messaging on TCP/IP Implementation Guide V1.0b).

**MBAP header** (Modbus TCP), 7 bytes, then the PDU:

| Bytes | Field | Value |
|---|---|---|
| 0-1 | transaction id `tid` | copied from the request into the response |
| 2-3 | protocol id `proto` | 0 |
| 4-5 | length | number of the bytes that follow: unit id (1) + PDU |
| 6 | unit id `unit` | the RTU address: 0 is a broadcast, 1 to 247 are devices |
| 7.. | PDU | 1 to 253 bytes; the first byte is the function code |

A request reading one holding register (function `03`, address `0000`, quantity `0001`, unit id 1) with transaction id `1234`:
```
12 34 00 00 00 06 01 | 03 00 00 00 01       MBAP header | PDU
```
**Modbus RTU frame**: unit id, PDU, then CRC-16/MODBUS as two bytes, low byte first.
```
01 | 03 00 00 00 01 | 84 0a      unit | PDU | CRC (low byte 84, high byte 0a)
```
The CRC starts at `0xFFFF` and shifts through the reflected polynomial `0xA001`, over the unit id and PDU bytes. Over the bytes `01 03 00 00 00 01` (hex `010300000001`) it is `84 0a`; the reply from unit id 1 carrying value `0x002A` is:
```
01 | 03 02 00 2a | 39 9b          unit | function 03, byte count 02, value 002A | CRC low 39, high 9b
```
A frame on the bus ends after 1.75 ms of silence, the fixed inter-frame time MB-SL gives for fast lines and the one every receiver in this lab uses (the simulation delivers bytes at once; the character time of the 19200 8E1 line is not modelled). The receiver keeps a frame until a pause of 1.75 ms or more after its last byte. On a 19200 8E1 line a character is 11 bits or 573 us, so 1.5 characters (**T1.5**) are 860 us and 3.5 characters (**T3.5**) are 2.0 ms. A pause inside a frame can be up to 860 us, a good reply may arrive in two or three parts with pauses of 300 to 600 us, and the gateway leaves at least 2.0 ms of silence before a request (R5).

**Exception reply PDUs** have the function code with bit `0x80` set, then one byte code:

| Code | Name | When the gateway sends it |
|---|---|---|
| `0x0B` | gateway target device failed to respond | a unit is silent or absent, or its reply is broken (wrong CRC, cut short, wrong address, wrong function); 200 to 500 ms after the request left the bus, or within 500 ms of a broken reply's request |
| `0x04` | server device failure | sent by a device and forwarded unchanged; it is not the gateway's answer to a dead unit, and a gateway that sends `0x04` for a timeout fails `no-answer` |
| `0x01`, `0x02` | illegal function, illegal data address | sent by a device and forwarded by you unchanged (R8) |
## 3. The rules
Rules R1 to R14 are judged on the logs of the simulation machines; each is listed with the check that judges it. The numbers are the limits you must meet.

| Rule | The rule in your gateway | Limit | Check |
|---|---|---|---|
| R1 | Two clients are connected and served at the same time. | each connect completes within 500 ms | `two-clients` |
| R2 | The response copies the transaction id and the unit id, has protocol id 0 and the length of what follows. | exact | `mbap` |
| R3 | A request split over two or three TCP segments, with pauses up to 50 ms, is served like a whole one. | 50 ms | `mbap` |
| R4 | Each accepted request appears once on the bus as unit id, unchanged PDU and correct CRC. | exact bytes | `rtu-request` |
| R5 | Before each request the bus was silent for T3.5, and no gap inside a request frame exceeds T1.5. | silence at least 2.0 ms; gap at most 860 us | `bus-timing` |
| R6 | A reply is taken whole although it arrives in parts with pauses below T1.5. | pauses 300 to 600 us | `replies` |
| R7 | A valid reply (CRC, address, function) goes back with its PDU unchanged, promptly. | at the client within 50 ms of the device's last byte | `replies` |
| R8 | An exception reply of a device is forwarded as it is. | exact | `replies` |
| R9 | A unit that does not reply gets the client exception `0x0B` (function + `0x80`). | 200 to 500 ms after the request left on the bus | `no-answer` |
| R10 | A broken reply (wrong CRC, cut short, wrong address, wrong function) is never forwarded; the client gets `0x0B`. | within 500 ms of the request | `broken-reply` |
| R11 | No request goes on the bus while another waits for its reply. | next request after the reply ended (R5) or 200 ms or more | `bus-timing` |
| R12 | Every request gets exactly one response, on its own connection, with the data of its own bus transaction. | exact | `own-answer` |
| R13 | Nothing goes on the bus that no client asked for, and no answer comes from a cache. | one frame per request; no unasked frame | `own-answer` |
| R14 | While one client waits for a dead unit, the other is still answered. | every response within 1.2 s of its request | `no-answer` |

Reference values to use where the rules leave a choice: response timeout **300 ms** (a silent unit is not retried), silence before a request **2.5 ms** (2.5 ms leaves room above the 2.0 ms rule). Devices reply within 150 ms, and a client's repeat timer is 1 s. A request answered `0x0B` after a broken reply is not forwarded from the device's bytes; the client gets the function code of its own request with bit `0x80` and code `0x0B`.
## 4. How you are graded
Your four files are compiled for the board and your pure functions are called on the host with values drawn for each run. If the build or the host suite is red, the run stops there. Then the five machines run for 32 s of simulated time, with plans, delays, faults and data drawn for each run. What your firmware prints on the console is shown in the report and not graded.

The quick check compiles `mbap.c` and `rtu.c` with the sample tests on the host, no simulation: `bash /workspace/firmware/tests/run.sh`. It costs about one second and prints `PASS` or `FAIL` for each sample. The full run is `bash /workspace/scripts/entrypoint.sh`; it builds Zephyr, runs the grader's host suite and the 32 s simulation and writes `/workspace/output/results.json` and `/workspace/output/report.html`. It costs about 1.5 to 2 minutes. `CG_SEED=<n>` replays a draw.

The report shows the score and the required checks that failed, the first failing check at the top ("Start here") with its expected value, actual value, virtual time and a hint, the full table of checks, the logs of the gateway and the four other machines, and a void banner when the platform failed to judge the run (exit code 3; it is not your fault and does not count).

| Check | Requirement | Passes when |
|---|---|---|
| `build` | - | your firmware compiles for the board |
| `native-tests` | - | 78 host cases of `mbap_parse`, `mbap_build`, `crc16_modbus`, `rtu_build`, `rtu_check` and `rtu_rx` return the right raw values |
| `trusted-inputs` | - | your build left the grader's files unchanged |
| `run-completes` | - | the simulation reached the end of its plan and every machine logged its END line |
| `two-clients` | R1 | both clients connect within 500 ms and get responses |
| `mbap` | R2, R3 | headers are right and every split request is answered |
| `rtu-request` | R4 | every request appears once on the bus with the right unit id, PDU and CRC |
| `bus-timing` | R5, R11 | silence before requests, gaps inside frames, one outstanding transaction |
| `replies` | R6, R7, R8 | reply in parts, whole reply and exception reach the client unchanged and within 50 ms |
| `no-answer` | R9, R14 | `0x0B` for a dead unit in 200 to 500 ms, and the other client within 1.2 s |
| `broken-reply` | R10 | `0x0B` within 500 ms and nothing of the broken frame at the client |
| `own-answer` | R12, R13 | one response per request with its own device's PDU, one frame per request, no cache |

A run is stopped and fails when your processor has been busy more than 60 % of the virtual time so far (looked at every tenth of the run). Firmware that sleeps between events stays far below that: the reference is busy about 0.16 % of the time. A run may use 340 s of processor time of the emulator (the reference has needed up to 112 s). A run stopped at this limit fails when your firmware used it up: no look was reached (some loops that never sleep slow the emulation that much), your processor was found busy for more than half of the time, or the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably busy, so run it again. A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address.

A check needs at least one positive fact: a silent gateway fails every run check. Some checks need to have seen a situation at least once, for example a split request that was answered. If the run never got there, the check fails and its detail line says `wanted state never happened` with the name of the situation. If one client finds the other client's answer or no answer at all, the report names the request and the time.
### Fields of a log line
| Field | In | Meaning |
|---|---|---|
| `n=` | client TX and RX lines, device RX lines | On client lines, the number of the request in the run's plan; on a device RX line, the number of bytes in the frame. |
| `ev=` | client TX, RX and QUIET lines | The kind of the request in the run's plan. |
| `txn=` | device REQ, TX, DROPPED and NOREPLY lines | The transaction id of the request. |
| `rule=` | device REQ, TX, DROPPED and NOREPLY lines | The number of the request in the run's plan. |
| `conn=` | client CONNECTED, CONNFAIL, TX, RX, QUIET, CLOSE, CLOSED_BY_SERVER, NOCLOSE and EOF lines | The number of the connection, counted from 1. |
| `len=` | client RX and RXBAD lines | The length in bytes of the ADU received. |
| `hex=` | client TX and RX lines, device RX and TX lines | The raw bytes of the frame or ADU, in hex. |
| `adus=` | client TX lines | The number of ADUs carried in that send. |
| `off=` | device REQ lines | The offset in bytes inside the received frame where the request begins. |
| `silence=` | device RX and REQ lines | The time in microseconds since the previous frame on the bus, or -1 for the first. |
| `gap=` | device RX and TX lines | The largest pause in microseconds inside the frame. |
| `end=` | device RX and TX lines | The time in microseconds of the frame's last byte. |
### Kinds of request in a run
The word that follows `n=<number>` in a detail line is the kind of that request in the run's plan.

| Kind | What the client or the device does |
|---|---|
| `mixed` | 26 requests (13 from each client) ask for a random read or a random write of a live unit, with think times of 50 to 250 ms and reply delays of 5 to 150 ms. |
| `split` | 6 requests (3 from each client) are sent in two or three TCP segments with pauses of 5 to 50 ms, cut first after 1 to 6 bytes or later inside the request. |
| `door_pulse` | 1 chosen client sends three requests to the fridge: write coil on (function 05), read coil (function 01), write coil off (function 05), each with a reply delay of 5 to 150 ms. |
| `twin` | 8 requests in four pairs from 8 to 10 s, one from each client in the same millisecond with the same transaction id, function (03 or 04) and quantity (1 to 60) on different units and addresses, with reply delays of 5 to 150 ms. |
| `exc01` | 2 requests (one from each client) use an unknown function code, and the device answers exception 0x01 with a reply delay of 5 to 150 ms. |
| `exc02` | 2 requests (one from each client) read an address 0 to 199 beyond the unit's table, and the device answers exception 0x02 with a reply delay of 5 to 150 ms. |
| `silent` | 3 requests go to a live unit that stays silent, so no reply comes and the client must get exception 0x0B in 200 to 500 ms. |
| `absent` | 2 requests go to a drawn unit id where no device exists, so no reply comes and the client must get exception 0x0B in 200 to 500 ms. |
| `slow` | 3 requests go to a live unit whose reply is delayed 130 to 150 ms. |
| `bad_crc` | 2 replies (one to each client) are sent with a bad CRC, so the gateway must not forward them and must answer exception 0x0B within 500 ms. |
| `truncated` | 2 replies (one to each client) are cut short by 1 to 3 bytes, so the gateway must answer exception 0x0B within 500 ms. |
| `wrong_addr` | 2 replies (one to each client) come from a different unit id, so the gateway must answer exception 0x0B within 500 ms. |
| `wrong_func` | 2 replies (one to each client) carry another function code, so the gateway must answer exception 0x0B within 500 ms. |
| `b2b` | 80 requests (40 from each client) run from 28 to 32 s with no think time, reads of up to 60 registers or writes of up to 30, and reply delays of 5 to 15 ms. |
| `subset` | 6 requests in three pairs between 1 and 8 s, where one client reads 8 to 40 registers and the other reads fewer registers wholly inside that range 80 to 300 ms later, with the same unit, function (03 or 04) and reply delays of 5 to 150 ms. |
## 5. Reading a failed check
Each failed check in the report has a hint and the detail line that follows its id. Five real examples from the starter and a wrong-gateway row:

- `native-tests`: `11 of 78 cases right; crc-0: crc16 returned 0; crc-1: crc16 returned 0; crc-9: crc16 returned 0; crc-256: crc16 returned 0; crc-r0: crc16 returned 0`
  The host cases ran but `crc16_modbus` and the other pure functions still return placeholders; look in `mbap.c` and `rtu.c` and run `bash /workspace/firmware/tests/run.sh`.
- `rtu-request`: `n=1 mixed: not on the bus`
  Request number 1 never appeared as an RTU frame; look in `gateway_run` for whether it ever calls `transact` or `rs485_send`.
- `bus-timing`: `no frames on the bus`
  The device logs contain no frame from your gateway, so the fail here is a symptom of a gateway that never sends; look for the first missing call to the bus.
- `no-answer`: `n=66 silent: never on the bus`
  The silent-unit request was never sent, so no `0x0B` exception could be timed; look at the request path and at the 300 ms response timeout.
- `own-answer`: `n=1 mixed: answered without its device`
  The client got a response without a matching reply from a device; look for an immediate `0x0B` answer or a response built from the wrong buffer.
## 6. Glossary
- **Modbus TCP**: the Ethernet side of the gateway; a request or response is a 7-byte MBAP header followed by a PDU on port 502.
- **Modbus RTU**: the serial side of the gateway; a frame is a unit id, a PDU and a CRC-16 low byte first on the RS-485 bus.
- **MBAP header**: the 7-byte Modbus TCP header holding transaction id, protocol id, length and unit id, all big-endian, where the length counts the unit id plus the PDU. `mbap_parse` returns the whole ADU length (6 + length) when complete, 0 when more bytes are needed and negative for a length of 0, 1 or above 254, while `mbap_build` copies the transaction id and unit id, writes protocol id 0 and sets the length to the PDU length plus one.
- **transaction id**: the two-byte number at the start of the MBAP header that pairs a response with its request; the response copies it unchanged.
- **protocol id**: the two-byte MBAP field that is zero for Modbus TCP; a response writes zero.
- **unit id**: the one-byte RTU address of a device; 0 is a broadcast and 1 to 247 are devices. A twin window gives two requests the same transaction id and function on different units and addresses, so an answer must follow its own request's unit id and data, not its transaction id alone.
- **PDU**: protocol data unit, the function code and data after the MBAP header in Modbus TCP or after the unit id in Modbus RTU, 1 to 253 bytes; the gateway forwards any PDU without interpreting the function code.
- **exception**: a reply whose function code has bit `0x80` set, followed by one one-byte code. A device exception is forwarded unchanged; exception `0x0B` is generated by the gateway when the bus transaction fails, and `0x04` is not its timeout code.
- **CRC-16/MODBUS**: reflected polynomial `0xA001` starting at `0xFFFF`, sent low byte first; the bytes `010300000001` have CRC `84 0a` and `010302002a` has CRC `39 9b`.
- **T3.5 and T1.5**: 3.5 and 1.5 character times of MB-SL, which are 2.0 ms and 860 us on the 19200 8E1 line: the silence the gateway leaves before a request and the largest gap allowed inside a frame. A receiver ends a frame after 1750 us of silence: a pause of 1.75 ms or more starts a new frame, and a reply cut into parts with pauses of 300 to 600 us is still one frame.
- **silence and gap**: silence is the time in us since the previous frame heard or sent on the bus; gap is the largest pause inside one frame. `rs485_send` sends bytes back to back, and no byte takes line time.
- **silent or absent unit**: a silent unit does not answer and an absent one has no device at its unit id. Each dead request gets exception `0x0B` 200 to 500 ms after the bus request, and the other client must still be answered within 1.2 s.
- **broken reply**: a reply with bad CRC, cut short (`truncated`), another unit address or another function. It is never forwarded, and the client gets `0x0B` within 500 ms of the request.
- **split request**: a request arriving over two or three TCP segments with pauses of 5 to 50 ms, including inside the MBAP header. One receive is not one request, so keep a per-client buffer and wait when a read is short or a partial ADU has arrived.
- **transaction**: one request on the bus and its reply, with only one transaction at a time. `transact` waits for bus silence, flushes stale receive bytes, sends one frame and returns the reply PDU length or a negative value after the 300 ms timeout.
- **twin window**: four exchanges near 8 to 10 s where both clients use the same transaction id, function and quantity on different addresses and units, started in the same millisecond. Routing an answer by transaction id alone fails `own-answer`.
- **cache and retry**: a cached read is not on the bus and fails `own-answer` and `rtu-request`; a retry of a silent unit puts a second unasked frame on the bus and fails `own-answer` R13.
- **back-to-back**: from 28 s to 32 s each client sends 40 exchanges without think time, with reply delays of 5 to 15 ms. A door coil pulse is a write on, a read and a write off, counted on the coils.
- **reply latency**: the time from the device's last byte to the client's receive, with a limit of 50 ms. The report measures it from the `end=` field of the device's transmit line.
- **host suite**: the 78 host cases named `crc-0` to `crc-256` and `crc-rN`, `parse-whole-N`, `parse-short-N` and `parse-length-*`, `build-N`, `rtubuild-N`, `check-good-N` and `check-bad-*`, and `rx-empty`, `rx-whole-N`, `rx-paused-N` and `rx-two-frames`. A good case returns the expected value and a bad case must return a negative number or be refused.

Level 2 exists and continues from this gateway.
