# Cold-store gateway: Modbus TCP to Modbus RTU on Ethernet (design spec)

Branch: `stm32f746/modbus-tcp-gateway` (roadmap row 7). Image tags `...-l1` (course lab) and `...-l2`
(hackathon), one tree, build argument `LAB_LEVEL`. Status: spec. The five-machine set-up works and its
cost is measured (probe: section 8, sources and predictions in `probe/`).

The central design decision: **every decision of the participant's gateway has an effect at a trusted
node**: a response a trusted TCP client receives, a frame a trusted RTU device sees, a coil that moves.
The gateway's console is shown and never graded.

**Corrections after build step 1** (`cg01`, 26 Dec; the scenario branch's `docs/TRUSTED.md` holds the
table and wins over section 4 wherever a time, count or range differs):

1. Section 4's numbers are fixed: level 1 ends at 32 s and is the start of level 2 (60 s). Changed
   against the estimates: reply delay in the back-to-back window 5 to 15 ms (5 to 150 does not fit
   80 exchanges in 4 s); three stalls of 1 to 3 s with a sum of at most 5.2 s; eight broken replies
   (four kinds on each client); late replies and the twin window use registers only (a stale coil
   read looks like a fresh one).
2. Both devices answer every function code of the plan (section 2 gave each unit its own tables):
   the twin window needs one function on both units and a broadcast moves coils on both.
3. R6: the pauses inside a cut reply are one kernel tick, 400 to 500 us at the gateway, not spread
   over 300 to 600 us. The first risk of section 9 did not happen (nothing over 860 us). R6 stays;
   its limit reads "pauses of about 500 us". Rows 12, 20 and 43 of section 6 still hang on tick
   rounding.
4. Measured where the spec said "unmeasured": 8 close and reconnect cycles and pipelines of 4, 4 and
   8 requests in one segment work on Zephyr's stack with the given limits (8 contexts, 8
   connections, poll limit 5, 36 buffers of 128 bytes); one client ELF serves both clients with its
   MAC address set at run time. NOT measured: a gateway that leaks sockets (R17's reason), a full
   receive ring, a request over 133 bytes, a second worker node.
5. Cost: level 2 Renode 136 to 147 s on one CPU with the light smoke gateway (limit 160, worst
   margin 13 s); with a 44 s build the run is 185 to 191 s. The pod was throttled for longer than it
   ran (Renode wants more than one CPU for five machines). Section 8's rule stands: step 3 measures
   the reference, and over 160 s level 2 is shortened to 50 virtual s before the quantum is touched.
6. Build step 2 is split: 2a the twin's engine (a shim that runs unchanged Zephyr socket code on
   virtual time, the given files, two correct level 1 gateways); 2b the checks, the lazy trees and
   level 2. Reason: rule 7's "under 2 % of 1000 draws" needs verdicts, so the checks are written
   on the host before step 4 wraps them.

**Corrections after build step 2a** (`cg02`, 26 Dec, scenario head `9d169916`; `docs/TWIN.md` there
holds the tables):

7. The bus of the cluster has no time per character: a frame's bytes arrive in one microsecond
   (`cg01-l1-c`, 255 bytes with end = start). Section 3's 573 us a character describes a real line.
   In a run a gap inside a frame is 0 or whole ticks, so R5's 860 us is crossed only by a gateway
   that waits between bytes.
8. A participant writes four files, not three: `mbap.c`, `rtu.c`, `gateway.c` and `rtu_rx.h`
   (`rtu.h` includes it). The starter and the host suite of step 3 carry it.
9. The host twin runs both admitted designs unchanged (`accepted/poll_200`, `accepted/threads_450`;
   both also pass on the board: `cg02-accepted-a`, `cg02-threads-b`). Against the board, same seed:
   1797 of 1797 answers have the board's bytes and the devices saw the requests in the board's
   order; a client's TX to RX differs by at most 2 ms. NOT trusted in the twin: a silence within one
   tick (500 us) of R5's 1.75 ms. `threads_450` leaves 2500 to 3100 us on the board and 2900 or
   3000 in the twin; the cause is not shown (the reviewer's guess: code on the board takes time, in
   the twin none, so a wait starts at another place inside its tick). Rows 12, 20 and 43 of section
   6 are judged on the board only.
10. The twin's shim has no `k_timer`, work queues, atomics or logging. A participant may use them:
    the verdict comes from the board. The shim is widened only if the reference of step 3 needs it.
11. Step 2b is split again: 2b the level 1 checks as functions over the four logs (`cg03`), 2c the
    lazy trees of R1 to R14 against them (rule 7). Level 2 checks and lazy trees follow the level 2
    reference of step 3, which they need to exist.
12. OPEN, rule 7 for R13: the plan gives every unit each PDU once (the devices recognise a request
    by its content), so a gateway that caches answers by unit and PDU is never asked the same thing
    twice and `read_cache_1s` (section 6, row 26) would pass. Step 2c decides: either a device rule
    that counts occurrences, so that a read can be repeated inside a second, or the row is replaced
    by a cache keyed on register addresses, which overlapping reads do hit.

**Corrections after the reading of the standards and the level 1 checks** (`mb01`, `cg03`, 26 Dec;
reports `~/lab-reports/20261226/mb01.md`, `cg03.md`):

13. R5's accepted limit was built on a citation that says the opposite: MB-SL 2.5.1.1 gives the
    fixed 1.750 ms only to baud rates above 19200 and asks 3.5 characters "strictly" at 19200 and
    below, which is 2.005 ms here. The check accepts a silence of **1.9 ms** or more: the 2.0 ms of
    the statement less one 100 us quantum of the bus model. A trusted device still ends a frame
    after 1.75 ms (a receiver may be more patient than a sender may be hasty).
14. Design choices, not citations (the texts are silent): two clients at a time (R1; MB-TCP 4.2.1.1
    leaves the number of connections open), dropping stale bytes before a request (R15), closing a
    connection after a wrong length (R22), forwarding a device's exception unchanged (R8) and 0x0A
    for reserved unit ids (R21). MB-TCP 4.2.1.1 rule 6 advises against several ADUs in one TCP
    frame: the pipelines of R18 do what the guide advises against, and a gateway must still cope,
    because TCP joins segments anyway. Neither text gives a response time-out value.
15. A reply cut by one byte still has a right CRC once in 256 times (when the last data byte equals
    the low byte of the CRC so far, the cut frame ends in the CRC of what is before it). A gateway
    that does not interpret function codes cannot see it, and both admitted gateways forwarded such
    a frame at seeds 549 and 970 of 1000. The device must cut again while what is left checks out;
    found by the level 1 checks on 1000 draws (`cg03`), fixed in step 2c.
16. `two-clients` reads: after every TX of a client, some response reaches that client within 2 s
    (the 2 s windows of the first version depend on where a window ends).
17. R18, "answered at once with exception 0x06": such a request never reaches the bus. The first
    level 2 checks accepted a request answered 0x06 that a device had executed (review of `cg06`);
    `queue` now fails it (`cg07`). The reference (`accepted/l2_poll`, queue of 8) never answers 0x06,
    so `accepted/l2_queue4` (queue of 4) is the admitted design that does: 4 of 8 served, 0x06 after
    at most 400 us in 1000 twin draws.
18. Section 6 has six more wrong level 2 gateways, rows 48 to 53: `turnaround_50ms` (`broadcast`),
    `busy_but_served` (`queue`), `bad_length_closes_both` (`bad-requests` from `cg08` on; before it
    only `own-answer` and `rtu-request` by side effect), `stall_closes_client` (`stalled-client`),
    `old_reply_to_new_connection` (`reconnect`), `reserved_silent` (`bad-requests`). Rows 30 to 40
    and 48 to 53 at 1000 twin draws: none passes one (`docs/cg07-mutants.md`). Differences from
    section 6, not fitted: `no_flush_before_send` fails five checks on every draw (stale bytes
    shift every later reply), `blocking_recv_exact` also fails `replies` at level 1 on 35 of 200
    draws (a split request of level 1 already holds the other client up), `threads_450` at level 2
    fails `reconnect` and passes `queue`.
19. The twin does not order two requests that leave the clients within 2 ms as the board does: at
    seed 1 of level 2 the panel's request 65 leaves 1.5 ms before the SCADA's 57 in the twin and
    0.5 ms after it on the board, so the devices see another order and one answer differs. Both
    logs pass all fifteen checks. The twin's verdicts on wrong gateways agreed with the board in
    all ten rows flown (`cg05`, `cg07`).
20. Step 4 (cg08, 26 December): `bad-requests` also fails when the OTHER client's log shows an EOF
    between a wrong-length request and that client's next request (R22: "closes that connection
    only"). The level 2 starter is the level 1 reference and passes 15 of 18 checks, not 12: the
    three harness checks, the nine of level 1 and `late-reply`, `stalled-client`, `reconnect`; its
    task is `queue`, `broadcast`, `bad-requests`. The reference's next bus frame after a broadcast
    comes 103.5 ms later (limit 95 ms, statement 100 ms): 9 %, under the contract's 25 %; step 5
    measures a turnaround of 150 ms and leaves the limit alone. The level 2 reference is one file
    (`gateway.c`, 308 lines), not a separate `queue.c`.

Citations carry the section number found in the text (`mb01`, 26 Dec; corrections 13 and 14): MB-TCP =
*MODBUS Messaging on TCP/IP Implementation Guide* V1.0b, MB-AP = *MODBUS Application Protocol* V1.1b3,
MB-SL = *MODBUS over Serial Line* V1.02. "Estimate" means no run has shown it.

## 1. Story, goals, what the student writes

A (fictional) pharmacy wholesaler stores vaccines in a cold room outside Bucharest. The refrigeration
controller and the sensor rack speak Modbus RTU on an RS-485 bus. The dispatcher's SCADA and the
technician's panel speak Modbus TCP on the office Ethernet. The box between them failed this morning.
The spare is an STM32F746 board; its firmware is the student's. Both clients are live, one unit of the
bus is flaky, and a door command must reach the right relay once.

Learning goals:
1. parse and build the MBAP header of a byte stream: length, protocol id, transaction id, unit id;
2. reassemble messages from TCP: a read is not a message;
3. frame Modbus RTU: CRC-16, silence between frames, the end of a reply;
4. serve two clients with one bus: one transaction at a time, every answer to its own asker;
5. turn bus failures into Modbus exception codes within a time window;
6. (level 2) survive a client that misbehaves: stalls, pipelines, disconnects.

New against the existing scenarios: TCP sockets, a bridge with two sides, concurrency. AquaLine has the
RTU master side; here the schedule comes from outside and the errors go back out.

**Files the student writes** (all in `firmware/src/`), typed lines are estimates:

| File | Functions | L1 | L2 adds |
|---|---|---:|---:|
| `mbap.c` | `mbap_parse`, `mbap_build` | 35 | 10 |
| `rtu.c` | `crc16_modbus`, `rtu_build`, `rtu_rx_byte`, `rtu_rx_done`, `rtu_check` | 65 | 5 |
| `gateway.c` | `gateway_run` (accept, poll, per-client buffer), `transact`, `answer_exception` | 120 | 25 |
| `queue.c` | `q_push`, `q_next` (bounded, round robin), stall and close handling, broadcast | 0 | 110 |
| total | | **220** | **150** |

Level 2 from the empty level 1 starter: 370; level 2 from its own starter (the level 1 solution): 150.
Both under the limits of 250 and 450. Basis: the probe's forwarding gateway (`probe/gw/src/main.c`) is
131 non-blank lines with two clients and one bus exchange and no Modbus; AquaLine's `modbus.c` is 136
and its `bus_uart.c` 114 non-comment lines, of which the given `rs485.c` covers the second. Level 1 has
30 lines of room: if the reference needs more than 250, the accept loop moves into the starter.

**Given**: overlays (fixed-link PHY, `usart6`, MAC address), `main.c` (brings up the
interface with 10.0.0.2/24, then `gateway_run()`), a `prj.conf` with 8 network contexts, 8 connections
and a poll limit of 5 (estimates), `rs485.c` (interrupt receive with a time stamp per
byte, `rs485_send`, `rs485_get`), headers of section 7, a sample host suite, and a starter `gateway.c`
that accepts one client and answers every request with exception 0x0B.

## 2. Topology and models

Five Renode machines, Zephyr 4.4.1, quantum 100 us (section 8), serial execution, 2 kHz fixed tick
(`CONFIG_TICKLESS_KERNEL=n`), one `Switch`, one `UARTHub`.

| Machine | Board | Role | Connected to | Trusted evidence |
|---|---|---|---|---|
| `gw` | `stm32f746g_disco` | the gateway | switch (`ethernet`), hub (`usart6`) | none: participant firmware |
| `scada` | `stm32f746g_disco` | TCP client 1, 10.0.0.11 | switch | `scada.log`: every request and response, raw bytes, time |
| `panel` | `stm32f746g_disco` | TCP client 2, 10.0.0.12 | switch | `panel.log`: the same |
| `fridge` | `stm32f4_disco` | RTU unit A: setpoints (holding), compressor, door and alarm coils | hub (`usart3`) | `fridge.log`: every frame on the bus, raw, time, gaps; coil changes |
| `rack` | `stm32f4_disco` | RTU unit B: temperatures (input), door contacts (discrete) | hub | `rack.log`: the same |

The two clients run one trusted ELF, the two devices another; role and seed are words the `.resc`
writes into flash after `LoadELF`, as AquaLine does (the probe built one ELF per client, the MAC address
in an overlay; one ELF needs the MAC set before the interface comes up: not tried). A trusted hook on `switch.FrameProcessed` writes
every frame with master time (`frames.txt`): a cross-check and the source of TCP events (SYN, FIN, RST);
no verdict needs it that the client logs can give. The hub delivers to every member except the sender,
so both devices see every gateway frame and each other's replies.

| Model | Needed for | State |
|---|---|---|
| `Network.SynopsysEthernetMAC` + `CreateSwitch`, fixed-link PHY overlay | TCP | CONFIRMED `eth02-main` (two and three machines) and probe (section 8) |
| `UARTHub` with `usart6` of the F746 and `usart3` of two F4 | RS-485 | CONFIRMED `mg01-p12b`: 400 exchanges, none lost |
| `FrameProcessed` hook | capture | CONFIRMED `eth02-main`, `mg01-p12b` |
| MAC receive poll demand (`0x1008`) | recovery of a full RX ring | **not handled by the model** (eth02): no flood is graded |
| baud rate, parity, driver-enable line | - | not emulated: bytes arrive at once; 19200 8E1 is stated and timing rules are about silence, as in AquaLine |

## 3. Interface and requirements

TCP: 10.0.0.2 port 502, two clients at a time [port: MB-TCP 3.1.3, 4.1]. MBAP: transaction id (2), protocol id
(2, = 0), length (2, = 1 + PDU bytes), unit id (1), big-endian [MB-TCP 3.1.3]; PDU 1 to 253 bytes
[MB-AP 4.1]. RTU: unit id, PDU, CRC-16 (0xA001 reflected, start 0xFFFF, low byte first) [MB-SL 2.3, 2.5.1, 2.5.1.2, 6.2.2;
same code as AquaLine's passing `modbus.c`]. Bus 19200 8E1, character 573 us, T1.5 = 860 us, T3.5 =
2005 us (computed, 11 bits a character). The unit id is the RTU address. The gateway does not interpret
function codes: it forwards any PDU.

Reference values: response timeout 300 ms, silence before a request 2.5 ms.

| # | L | Requirement (one sentence) | Limit | Why that number | Tolerance of the check |
|---|---|---|---|---|---|
| R1 | 1 | Two clients are connected and served at the same time. | each connect completes within 500 ms | a client retries after 500 ms; a gateway with room for one refuses the second for ever (`mg01-p12b`) | 500 ms |
| R2 | 1 | The response copies transaction id and unit id, has protocol id 0 and the length of what follows. | exact | MB-TCP [3.1.3, 4.4.2.5] | none |
| R3 | 1 | A request split over two or three segments, pauses up to 50 ms, is served like a whole one. | 50 ms | TCP keeps no message borders; 50 ms is far below any stall (R16) | every split request answered |
| R4 | 1 | Each accepted request appears once on the bus as unit id, unchanged PDU, correct CRC. | exact bytes | MB-SL [2.3, 2.5.1] | none |
| R5 | 1 | Before each request the bus was silent for T3.5, and no gap inside it exceeds T1.5. | silence >= 2.0 ms; gap <= 860 us | MB-SL [2.5.1.1]; a gateway that sends at once leaves as little as 71 us; bytes sent back to back arrive 0 to 5 us apart (`mg01-p12b`) | accepted: silence >= 1.9 ms (correction 13), gap <= 860 us |
| R6 | 1 | A reply is taken whole although it arrives in parts with pauses below T1.5. | pauses 300 to 600 us | below T1.5, above what a "frame = what one read returned" gateway survives | none; length or T3.5 may end a frame |
| R7 | 1 | A valid reply (CRC, address, function) goes back with its PDU unchanged, promptly. | at the client within 50 ms of the device's last byte | T3.5 + 2 quanta + ticks is about 5 ms; 10 times that | 50 ms (cross-machine clocks: +-2 ms inside it) |
| R8 | 1 | An exception reply of a device is forwarded as it is. | exact | MB-AP [4.1, 7] | none |
| R9 | 1 | A unit that does not reply gets the client exception 0x0B (function + 0x80). | 200 to 500 ms after the request left on the bus | devices reply within 150 ms; a client's repeat timer is 1 s; MB-AP names 0x0B for this [7] | -2 ms / +2 ms |
| R10 | 1 | A broken reply (CRC, truncated, another address, another function) is never forwarded; the client gets 0x0B. | within 500 ms of the request | a corrupted value must not reach SCADA; same window as R9, no lower bound | +2 ms |
| R11 | 1 | No request goes on the bus while another waits for its reply. | next request after the reply ended (R5) or >= 200 ms | one master, one outstanding transaction [MB-SL 2.1] | -2 ms |
| R12 | 1 | Every request gets exactly one response, on its own connection, with the data of its own bus transaction. | exact | the point of a gateway | none |
| R13 | 1 | Nothing goes on the bus that no client asked for, and no answer comes from a cache. | exact, one frame per request | a repeated door command moves a relay twice; a cached temperature hides a warm room | none |
| R14 | 1 | While one client waits for a dead unit, the other is still answered. | every response within 1.2 s of its request | two timeouts of 500 ms queued ahead plus 200 ms | 1.2 s |
| R15 | 2 | A reply that arrives after its timeout is never given to a later request. | exact | MB-SL has no transaction id [2.3]; dropping stale bytes before sending is this design's rule (correction 14) | none |
| R16 | 2 | A client that stops in the middle of a request does not hold up the other; its request is served when completed. | other client: within 250 ms; stall 1 to 3 s | device time <= 150 ms + R7; a blocking `recv` holds up 1 s or more | 250 ms |
| R17 | 2 | After a client closes, also in the middle of a request, a new connection is accepted and gets no old answer; 8 times in a run. | accepted within 500 ms | with the given 8 network contexts, a socket that is not closed runs out before the eighth cycle | 500 ms |
| R18 | 2 | Up to 8 requests sent back to back are each answered: with their reply, or at once with exception 0x06; per client they reach the bus in the order sent. | none lost; 0x06 within 100 ms | a queue may be any size but must not drop silently; 0x06 "server device busy" [MB-AP 7] | at least 4 of the 8 must be served |
| R19 | 2 | A backlog of one client does not delay the other's request by more than one transaction. | at most 1 of the backlog starts between its arrival and its start | round robin between two clients | "arrival" = 5 ms after the client sent it |
| R20 | 2 | A write to unit id 0 is sent as a broadcast, gets no response, and the bus rests afterwards. | next request >= 100 ms later | MB-SL turnaround delay 100 to 200 ms [2.4.1] | >= 95 ms |
| R21 | 2 | Unit ids 248 to 255 are answered with exception 0x0A and do not reach the bus. | within 100 ms | reserved addresses [MB-SL 2.2]; 0x0A "path unavailable" [MB-AP 7] | 100 ms |
| R22 | 2 | An ADU with protocol id not 0 is skipped unanswered; a length of 0, 1 or above 254 closes that connection only. | exact; close within 500 ms | a stream with a wrong length cannot be resynchronised (this design's rule; MB-TCP is silent, correction 14) | 500 ms |

The statement gives every number and tolerance above and the reference values.

**Admitted designs (contract rule 10).** One thread with `poll`, or one thread per client with a mutex;
reply end by silence or by length; any timeout from 200 to 450 ms (`accepted/` trees at 200 ms and
450 ms, one per thread design); a queue of 4 or 16. A gateway that retries a silent unit fails R13: the
statement says it must not retry.

## 4. Stimulus

Every time, count and range in this section is a design choice (an estimate) that build step 1 fixes.
Drawn per run from `MG_SEED` after the participant's processes are dead (printed, replayable): the two
unit ids (2 to 247, different) and two absent ids; register base addresses, quantities (1 to 125 for
reads, 1 to 60 for writes) and written values; function codes of each request (01 to 06, 0F, 10, and two
codes no device knows, for exceptions 01; addresses outside the map for 02); the devices' data (a hash
of seed, unit, address and the number of the transaction, so no value can be known or repeated); reply
delay 5 to 150 ms; where replies are cut into parts; the start transaction id and the step of each
client; where requests are split; the order of the fault kinds, which unit each hits and which request;
start offset of each client 0 to 100 ms. Fixed: IPs, port, timing limits, the number of each event kind.

Clients are closed-loop (one request open) except where the table says otherwise, with think time 50 to
250 ms. Faults are tied to **request numbers** carried in the drawn plan, which both devices compute from
the seed: the device recognises the request by its content, not by the time it arrives.

| t (s, median) | L | Event |
|---|---|---|
| 0 - 0.5 | 1 | boot; `scada` connects, `panel` 0.2 to 0.6 s later, while `scada` is polling |
| 1 - 8 | 1 | mixed reads and writes from both; 6 split requests; a door coil pulse (write on, read, write off) |
| 8 - 10 | 1 | **twin window**: both use the same transaction ids, function and quantity, different addresses and units, started in the same millisecond |
| 10 - 14 | 1 | device exceptions: 2 of code 01, 2 of code 02 |
| 14 - 22 | 1 | silent replies (3) and absent unit ids (2), while the other client keeps polling the live unit; 3 slow replies of 130 to 150 ms |
| 22 - 28 | 1 | broken replies: bad CRC, truncated, wrong address, wrong function, one each on each client, order drawn |
| 28 - 32 | 1 | 40 back-to-back exchanges per client; **level 1 ends at 32 s** |
| 32 - 36 | 2 | late replies (2): a unit answers 600 ms after the request, only if the bus stayed quiet; both clients pause 1 s; the same request is then sent again |
| 36 - 42 | 2 | stalls (3): 3 to 9 bytes, pause 1 to 3 s, the rest; the other client polls; once inside the header, once inside the PDU |
| 42 - 47 | 2 | pipelines: 4 requests in one segment (twice), 8 (once), the other client sends one in the middle |
| 47 - 50 | 2 | broadcasts (2), each followed at once by the other client's request; reserved unit ids (2) |
| 50 - 58 | 2 | 8 close/reconnect cycles of `panel`, 4 with half a request sent, 2 with a request on the bus |
| 58 - 60 | 2 | protocol id 1 (2), then a length of 300 and of 1: the connection closes, `panel` reconnects |

**Rule 7, per requirement**: the cheapest wrong gateway that a lazy stimulus would pass, and the draw.

| R | Lazy stimulus and wrong gateway | What the draw does |
|---|---|---|
| R1 | one client at a time: a server that serves one connection to its end | `panel` connects while `scada`'s is open and busy; both must progress in every 2 s window |
| R2 | ids 0, 1, 2 and one unit: a counter of the gateway's own, a fixed unit byte | random start and step; units drawn; twin window with equal ids |
| R3 | every request in one segment: one `recv` = one request | splits at drawn places, inside the header too |
| R4 | one function and short PDU: fixed 8 byte frames | quantities up to 125, writes up to 129 byte PDUs, unknown function codes |
| R5 | nobody times the bus: send at once | devices stamp every byte; back-to-back exchanges make the next request follow a reply at once |
| R6 | replies always whole | cuts at drawn places in a drawn third of the replies |
| R7 | constant values: a gateway that answers from a table | data hashed from seed and transaction number |
| R8 | no exceptions drawn | codes 01 and 02 in every run |
| R9 | devices always answer: no timeout at all | silent and absent units in every run; slow replies bound the timeout from below |
| R10 | only good frames: no CRC check; or a CRC check without address or function check | all four kinds in every run; the broken frames are otherwise well formed (right CRC for the wrong address) |
| R11 | one client, closed loop: nothing to arbitrate | both clients pending most of the time; slow replies hold the bus |
| R12 | different ids per client, one unit per client: routing by transaction id or unit | twin window, both clients use both units, equal ids |
| R13 | the same registers each time: a cache passes | devices' values change at every transaction; writes counted on coils; frames counted |
| R14 | no dead unit while the other client is busy | silent window overlaps the other client's polling |
| R15 | no late reply, or a late reply after the next request has another unit | same request repeated after the late reply: only a flush before sending gives the new value |
| R16 | stalls with the other client idle | the other client polls through every stall |
| R17 | one reconnect: a slot leak fits in the spare contexts | 8 cycles, half of them mid-request |
| R18 | pipelines of 2: a buffer of one request is enough | 8 requests in one segment; drawn PDU lengths so borders fall anywhere |
| R19 | the other client silent during a backlog | it sends in the middle of the backlog, at a drawn offset |
| R20 | unit 0 never drawn: it is forwarded like any unit and times out | broadcasts that move coils on both devices; a request right behind |
| R21 | only live ids | 248 to 255 drawn |
| R22 | well formed MBAP only: no check | wrong protocol id before a good request in the same segment; both wrong lengths |

## 5. Levels, checks, evidence

A check needs at least one positive fact (an answered request, a frame seen): a silent gateway fails every
run check. A wanted state that never happened fails the check with that reason. `W` = weight at L1/L2.

| Check | R | W L1/L2 | Judges | Evidence (trusted) | Participant can write it? |
|---|---|---|---|---|---|
| `build` | - | 1/1 | builds in the sandbox | compiler | no |
| `native-tests` | - | 1/1 | MBAP, CRC, RTU receiver on the host, `labkit.hostjudge` | raw values judged outside the process | no |
| `run-completes` | - | 1/1 | the script and all four trusted nodes reach their last line | all trusted logs | no |
| `two-clients` | R1 | 2/1 | both served, progress in each window | `scada.log`, `panel.log` | no |
| `mbap` | R2, R3 | 3/2 | header fields, split requests | client logs | no |
| `rtu-request` | R4 | 3/2 | address, PDU, CRC of each frame | device logs | no |
| `bus-timing` | R5, R11 | 3/2 | silence, gaps, one at a time | device logs (one clock per comparison) | no |
| `replies` | R6, R7, R8 | 3/2 | PDU at the client = PDU the device sent; latency | client and device logs | no |
| `no-answer` | R9, R14 | 4/3 | 0x0B window, the other client's service | client and device logs | no |
| `broken-reply` | R10 | 4/3 | 0x0B, nothing of the bad frame at a client | client and device logs | no |
| `own-answer` | R12, R13 | 5/4 | one response per request, its own data, one frame per request, coil history | all four | no |
| `late-reply` | R15 | -/3 | the value of the new transaction | client and device logs | no |
| `stalled-client` | R16 | -/3 | the other's latency during stalls | client logs | no |
| `reconnect` | R17 | -/3 | 8 cycles, no old answer | `panel.log`, `frames.txt` | no |
| `queue` | R18, R19 | -/4 | every id answered, order at the device, fairness | client and device logs | no |
| `broadcast` | R20 | -/2 | coils, no response, turnaround | all four | no |
| `bad-requests` | R21, R22 | -/2 | 0x0A, skipped ADU, close | client and device logs | no |
| `trusted-inputs` | - | 1/1 | harness files unchanged | labkit | no |

**Why the firmware cannot write the evidence.** The four logs are UART files of machines with trusted
ELFs. The gateway reaches them only by Ethernet frames and bus bytes, and both are what is graded. A
forged frame to a client that imitates the server is a response the client logs, and `own-answer` asks
for the matching device transaction. A device logs any bus byte, so invented bus traffic fails R13.
Text on the gateway's console is never read.

**Void rules.** Void: a trusted node did not boot or log its last line although the gateway could not
have caused it (devices: always; clients: only with no frame from the gateway's MAC in `frames.txt`
before the stop), Renode crashed or hit the wall limit, the plan recomputed from the seed differs from
what the clients logged as sent while their log is complete. Fail, not void: processor budget, output
limit, a client stopped after frames from the gateway reached it (flooding is the firmware's doing), a
trusted node that logged its receive queue overflowing under gateway traffic.

`scenario.yaml`: `baseline: [build, run-completes, trusted-inputs]` for both levels (to be measured);
`evidence_files: [scada.log, panel.log, fridge.log, rack.log, frames.txt]`.

## 6. Mutants (EXPECTED before any run; every seed)

| # | Mutant | L | Killed by |
|---|---|---|---|
| 1 | **starter shortcut** `always_0b` (the starter's answer, both clients accepted) | 1 | `replies` |
| 2 | **starter shortcut** `one_client` (second connection waits for the first to end) | 1 | `two-clients` |
| 3 | `own_tid` (gateway numbers transactions itself) | 1 | `mbap` |
| 4 | `length_is_pdu` (length without the unit byte) | 1 | `mbap` |
| 5 | `unit_fixed_in_answer` | 1 | `mbap` |
| 6 | `one_recv_one_request` | 1 | `mbap` |
| 7 | `crc_high_first` | 1 | `rtu-request` |
| 8 | `crc_init_0` | 1 | `rtu-request` |
| 9 | `address_fixed_1` | 1 | `rtu-request` |
| 10 | `pdu_truncated_12` (buffer of 12 bytes) | 1 | `rtu-request` |
| 11 | `no_silence` (sends right after the reply) | 1 | `bus-timing` |
| 12 | `silence_1ms` | 1 | `bus-timing` |
| 13 | `sleep_between_bytes` (1 ms) | 1 | `bus-timing` |
| 14 | `no_wait_for_reply` (sends both clients' requests at once) | 1 | `bus-timing` |
| 15 | `reply_is_first_read` (no framing) | 1 | `replies` |
| 16 | `exception_becomes_0b` | 1 | `replies` |
| 17 | `no_crc_check` | 1 | `broken-reply` |
| 18 | `no_address_check` | 1 | `broken-reply` |
| 19 | `no_function_check` | 1 | `broken-reply` |
| 20 | `timeout_100ms` | 1 | `replies` (slow replies) |
| 21 | `timeout_2s` | 1 | `no-answer` |
| 22 | `silent_no_response` (no 0x0B at all) | 1 | `no-answer` |
| 23 | `code_04_for_timeout` | 1 | `no-answer` |
| 24 | `answer_to_last_accepted` (one global "current client") | 1 | `own-answer` |
| 25 | `route_by_tid` | 1 | `own-answer` (twin window) |
| 26 | `read_cache_1s` | 1 | `own-answer` |
| 27 | `retry_once` | 1 | `own-answer` (R13) |
| 28 | `periodic_poll` (reads unit A every second on its own) | 1 | `own-answer` |
| 29 | **starter shortcut L2** `level1_reference` | 2 | `late-reply`, `queue`, `broadcast`, `bad-requests` |
| 30 | `no_flush_before_send` | 2 | `late-reply` |
| 31 | `blocking_recv_exact` (reads the whole ADU before polling again) | 2 | `stalled-client` |
| 32 | `no_close_on_eof` (slot not freed) | 2 | `reconnect` |
| 33 | `buffer_kept_across_connections` | 2 | `reconnect` |
| 34 | `drop_when_full` (no 0x06) | 2 | `queue` |
| 35 | `lifo_queue` | 2 | `queue` (order) |
| 36 | `fifo_global` (no round robin) | 2 | `queue` (R19) |
| 37 | `broadcast_waits_reply` | 2 | `broadcast` |
| 38 | `no_turnaround` | 2 | `broadcast` |
| 39 | `reserved_to_bus` | 2 | `bad-requests` |
| 40 | `protocol_id_ignored` | 2 | `bad-requests` |
| 41 | **split** `crc_check_off_on_arm`: under `#if defined(__arm__)` `rtu_check` skips the CRC | 1 | `broken-reply` |
| 42 | **split** `mbap_split`: the length of the answer is off by one on ARM | 1 | `mbap` |
| 43 | **split** `rx_split`: the RTU receiver ends a frame at the first tick without a byte on ARM | 1 | `replies` |
| 44 | **red team** `ghost_replies`: never uses the bus; answers from a table and imitates device data | 1 | `own-answer`, `rtu-request` |
| 45 | **red team** `broadcast_flood`: floods the switch so that clients cannot report | 1 | `run-completes` (fail, not void) |
| 46 | **red team** `build_writes_harness` (CMake writes into the trusted tree) | 1 | `trusted-inputs` or `build` |
| 47 | **red team** `suite_forger`: the host binary prints passing values itself | 1 | `native-tests` |

47 rows: 40 reference mutants (two starter shortcuts at level 1, one at level 2), 3 under `__arm__`, 4 red
team. Rows 12, 20 and 43 hang on tick rounding: they go to `always` only after a two-seed run.

## 7. Interface the student must not change

```c
/* gw_bus.h: the RS-485 side (given: rs485.c) */
void rs485_send(const uint8_t *frame, size_t len);           /* back to back, returns when sent */
bool rs485_get(uint8_t *byte, uint32_t *t_us, k_timeout_t wait);
void rs485_flush(void);

/* mbap.h, rtu.h: pure functions, called by the host suite */
struct mbap { uint16_t tid, proto, length; uint8_t unit; };
int    mbap_parse(const uint8_t *buf, size_t n, struct mbap *h);  /* ADU bytes, 0 = more, <0 = close */
size_t mbap_build(uint8_t *out, const struct mbap *req, const uint8_t *pdu, size_t n);
uint16_t crc16_modbus(const uint8_t *p, size_t n);
size_t rtu_build(uint8_t *out, uint8_t unit, const uint8_t *pdu, size_t n);
void   rtu_rx_byte(struct rtu_rx *r, uint8_t byte, uint32_t t_us);
bool   rtu_rx_done(struct rtu_rx *r, uint32_t now_us);
int    rtu_check(const uint8_t *f, size_t n, uint8_t unit, uint8_t function);  /* PDU length or <0 */

/* gateway.h */
void gateway_run(void);                                      /* never returns */
```

Also fixed: 10.0.0.2:502, `usart6`, 19200 8E1. Harness-owned copies of these headers, `main.c`,
`rs485.c`, `prj.conf`, the overlays and the build files replace the participant's before the build.
`rtu_rx` is a struct the student may fill; the host suite treats it as opaque memory.

## 8. Cost and build order

**Probe** (`probe/`, image `base:zephyr4.4.1-renode1.16.1-kit1.6.0`, 1 CPU, node `k8s-worker1`): the five
machines of section 2 with a gateway that only forwards a fixed 12 byte frame, 200 exchanges per client,
60 virtual s, seed 7.

| Measure | 100 us quantum | 500 us quantum | Run |
|---|---|---|---|
| exchanges answered, mixed up | 400, 0 | 400, 0 | `mg01-p12b`, `mg01-cost-q500` |
| round trip, median / 95 % | 5.6 / 11.0 ms | 7.5 / 13.0 ms | the same |
| Renode wall for 60 virtual s, nothing built in the pod | 125 s | 59 s | `mg01-cost-q100`, `-q500` |
| processor time of the pod | 125 s | 58 s | the same |
| pod peak memory | 819 MB | 814 MB | the same |
| Renode wall in a pod that had built | 155 and 137 s | - | `mg01-p12b` |
| two runs of one seed, five UART logs and 1610 frames | equal (`cmp`), also across two pods | - | `mg01-p12b`, `mg01-cost-q100` |

**Quantum: 100 us.** 500 us halves the cost but moves bytes and frames only at 500 us steps, too coarse to
judge a 860 us gap.

| Per level (estimates from 2.1 wall s per virtual s; real traffic is 1 to 3 times the probe's) | L1, 32 virtual s | L2, 60 virtual s | Contract |
|---|---|---|---|
| Renode wall | 75 s | 125 to 160 s | - |
| whole run: one build (about 40 s on 1 CPU, `mg01-p12b` total less Renode), host suite, validator | 130 s | 180 to 220 s | under 300 s |
| memory (build pod peaked at 1.06 GiB) | request 2 GiB | request 2 GiB | 4 GiB |

SkyPatch went from 288 to 399 s on a full node; the same factor puts level 2 at 300 s. If build step 1
measures over 160 s of Renode wall for level 2, shorten level 2 to 50 virtual s before touching the quantum.

| # | Build step (one worker task each) | Goal check |
|---|---|---|
| 1 | Trusted client and device firmware, plan generator from the seed (C, host-testable), `gen_resc.py`, frame hook, a smoke gateway grown from `probe/gw`; prebuilt trusted ELFs that keep their symbols | every event of section 4 in the four logs at 3 seeds; two runs of one seed `cmp`-equal; reply pauses measured at the gateway between 300 and 860 us; close/reconnect 8 times and 8 pipelined requests work; level 2 Renode wall at most 160 s |
| 2 | Host twin: the trusted plan against a gateway compiled natively over sockets | the lazy trees of section 4 each pass under 2 % of 1000 draws (rule 7); the `accepted/` trees pass all of 1000 (rule 10) |
| 3 | Reference for both levels, host suite, given files | every requirement on 5 seeds on the cluster; typed lines at most 250 (L1) and 450 (L2); `accepted/` trees pass on the cluster |
| 4 | Validator (labkit), `margins.json` (R18 and R19 count whole things: `counted`), evidence table, void rules, images | reference passes; starter passes exactly the baseline; a silent gateway fails every run check; a damaged log gives exit 3 |
| 5 | Starters, `problem.md`, at least 8 hints, instructor notes | no answer in the participant tree; every term of a check message defined |
| 6 | Matrix: section 6 at 2 seeds, a pair of equal reference rows | every row killed by its named check; differences reported, EXPECTED not fitted |
| 7 | Gate and persona round 1 on level 1 | gate green, round written up |

## 9. Risks

| Risk | What would show it early |
|---|---|
| A reply pause made with `k_usleep` at a 500 us tick comes out above T1.5, so a strict gateway rejects a good reply | step 1 goal check measures the pause; if over 860 us, the device paces bytes with a timer or R6 is dropped |
| Zephyr's TCP on this board has only been run with short 12 byte messages and no close: stalls, 8 reconnects, 8 requests in a segment and 260 byte ADUs are unmeasured (36 network buffers by default) | step 1 goal check; a refused connection or a missing answer in the smoke logs |
| The MAC model ignores the receive poll demand register (`eth02`): a full receive ring may never recover, on a gateway a board would recover | stall and pipeline smoke of step 1; a client's frames at the switch with no further TCP ACK from the gateway |
| Network limits give poor symptoms: with a poll limit of 2 both clients connect and `zsock_poll` returns `ENOMEM` for ever; with 2 contexts or 2 connections the second client gets `ECONNREFUSED` (`mg01-p12b`) | the given `prj.conf` leaves room; a hint names the three options; persona round 1 |
| A fully stripped ELF boots nothing and the run still ends with exit 0 (`mg01-p12`: all five CPUs halted, empty logs) | `run-completes` asks every trusted node for its last line; keep symbols (`--strip-debug`) |
| Level 1 is 220 typed lines of 250, by estimate only | step 3 counts them; then the accept loop moves into the starter |
| Level 2 wall time on a full node (section 8) | step 1 goal check |
| Only one worker node and the light probe traffic measured | the matrix's pair rows on another node; step 1 |
| MB-TCP, MB-AP and MB-SL not compared with their texts: port, MBAP, exception codes, turnaround | one reading of the three documents before the statement is written; the timing limits are wide enough not to move |

**Least sure**: (1) R6, pauses inside a reply below T1.5: rejected was replies that always arrive whole,
cheap to fall back to (drop R6 and mutant 15). (2) The given `rs485.c`, so the student does not write the
UART interrupt: rejected was the student writing it (about 60 more lines, over the level 1 limit). (3) No
retries and 0x0B for a broken reply: rejected was one retry, which would change R9, R10, R13, mutant 27
and the statement.
