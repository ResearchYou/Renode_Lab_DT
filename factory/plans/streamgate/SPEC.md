# StreamGate: a telemetry gate whose slow TCP client must not hurt the others (design spec)

Branch `dev/stream-spec`; candidate C10 (StreamGate) of [`../CANDIDATES-S3.md`](../CANDIDATES-S3.md). Status: spec, **repaired by `sg03`**: the judge now accepts every server the statement allows, including designs that look only every 10 or 40 ms (reaction time `REACT_US = 60 000 us`; records within 60 ms of a HELLO completion or close are optional, LOST counts accept any choice of the optional records); build step 1 flies the twin (`dev/stream-spec` holds the model, the scenario branch the bench). Two `stm32f746g_disco` boards, fixed link, quantum 100 us, tick 2000 Hz (measured in the probe, section 9). Host model [`gate.py`](gate.py) (standard library only), tests [`test_gate.py`](test_gate.py). Numbers are from `python gate.py --runs 1000` (seeds 1..1000) and `--first 50001` (seeds 50001..51000), `--jobs 3`; the wall seconds are in section 8. The verdicts below are the host model's; the accepted designs and wrong rows flown on the twin with a smoke server are listed in the scenario's `docs/`, and no course reference has flown.

## 1. Story, goals, what the student writes

**This statement is the standard.** Every level's statement carries its rules in full: the datagram fields and CRC, the stream frame bytes, the ports, the receive window and the blocking-send timeout, the queues, the LOST rule, the four client roles, the latency, catch-up, silent and full limits, and the run caps. Level 2 repeats all of level 1 and adds the slow, silent and fifth client; none says "as in level 1".

Four sensors on one trusted board push 48-byte telemetry records (50 records a second in all) by UDP to a concentrator; operator clients connect by TCP and subscribe to a mask of sources. The concentrator checks each datagram, drops repeats and spoiled records, frames each good record's first 44 bytes to every client that asked for its source, and must keep serving fast clients when one client stops reading, when one application goes silent, and when one client too many connects. A record is never lost for a healthy client, never duplicated, and never sent to a client that did not ask for its source. The student writes the codec, the repeat filter and the bounded queue as pure functions, then the server on Zephyr's socket API.

**How it differs from ColdGate, its nearest scenario.** ColdGate is Modbus TCP (request and answer) to an RS-485 bus: a client asks, the bridge relays one request to one register device, returns one answer with a transaction id, and busy or timeout answers are errors. StreamGate has no request/answer: four sensors push records continuously, several clients subscribe by mask, and the difficulty is the TCP stream itself under backpressure — a peer receive window that fills at 4096 bytes, a non-blocking send that accepts 16 of 48 bytes and then EAGAIN, a blocking send that waits 10.0 s and returns ENOBUFS, a bounded per-client queue that must drop oldest and report exact LOST gaps, a slow client that must stay open for a 5 to 12 s stall, an application silence that TCP keepalive cannot see, and a fifth connection that must be closed in 500 ms. ColdGate's clients always read their reply; StreamGate's slow client does not.

**Learning goals:**
1. validate a 48-byte big-endian datagram with CRC-32 and reject shortened, lengthened, version-wrong and corrupted datagrams;
2. frame a byte stream with a 16-bit length prefix and type byte, handling split and glued TCP segments (a HELLO in two segments, a PING and HELLO in one segment);
3. suppress repeated sensor records and apply a per-connection source mask;
4. keep a bounded per-client queue of 16 or 64 records, drop the oldest waiting record when full, and put a LOST frame with the exact missing count in each gap;
5. write socket code that handles partial sends, EAGAIN, a 10 s blocking send and the 4096-byte peer window, without letting one slow client block the others;
6. detect an application that stops sending frames (3.0 to 4.0 s) although its TCP stack still answers keepalive, and enforce four concurrent clients while closing a fifth within 500 ms.

**Typed lines** (estimate: non-blank C lines of the pure functions and the reference policy, sketched from the host model's pure functions and `factory/spikes/stream-probe/fw/s/src/main.c`, plus 20 %; step 3 counts the real reference):

| Part | L1 (from the starter) | L2 adds |
|---|---:|---:|
| pure: `sg_check_datagram`/CRC 28, `sg_parser` 22, `sg_repeat_filter` 12, `sg_queue` 24 | 86 | - |
| server loop, poll, accept, client read/HELLO/PING, mask | 45 | 10 (silent timer, fifth slot) |
| per-client queue, partial send loop, LOST markers, close | 50 | 16 (slow queue bound, LOST exact gaps, catch-up) |
| raw sum / estimate with +20 % | 181 / **217** | 207 / **249** (includes the L1 parts; 26 added) |

One number a level: **217** typed lines for level 1 and **249** for level 2, both ≤ 250. Step 3 counts the real C; if level 2 is under 60 typed lines from its own starter the starter gives only stubs, which is not the case here.

## 2. Topology, the plant and the bench

```
  plan (seed) --> trusted board P (four UDP sensors, all TCP clients)
                    UDP 48-byte records -> S:5000        TCP client frames -> S:502
                    UDP/TCP on the switch <------------- S:502 DATA/LOST frames --- board S (student)
                    P console log (sensor and client actions, read frames, time)
  switch capture of every frame, with Renode's time; S's TCP payload per connection reassembled
  from capture, retransmissions removed
```

**D1. Two machines.** Board S is the participant's; board P is trusted firmware (written in build step 1) that plays four sensors and all clients after the drawn plan. The evidence is the capture of every frame on the switch with Renode's time and P's console log (what each client and sensor did, when). S's console is shown, never judged. The host model represents both as structured records: capture entries `MODEL`, `STAMP`, `UDP`, `TCP`, `END`; P log entries `MODEL`, `STAMP`, `SENSOR`, `CONNECT`, `CONNECT_RESULT`, `SEND`, `STOP_READ`, `RESUME_READ`, `STOP_FRAMES`, `CLOSE`, `EOF`, `STACK_ALIVE`, `RECV`, `RECV_LOST`, `END`. The future C#/Zephyr bench writes the same fields as text lines with time in us; `evaluate(capture, client_log, plan)` reads only those two streams and the plan. `evaluate` reads no `TASKERR` line: a Python design exception is not a capture line; what a design that raises owes is simply absent (and `test_gate.py` fails an accepted design that raised). P's `RECV` and `RECV_LOST` lines stay in the log and are not judged: latency is measured on the capture, from the sensor's UDP frame to the last byte of the DATA frame on the switch; the P lines still judged are `MODEL`/`END`/`STAMP` (void/completion), `SENSOR` (the trusted stimulus matches the plan), `CONNECT`/`CONNECT_RESULT` (served connections and void), and `STOP_READ`/`RESUME_READ` (the catch-up window).

**D2. Datagram, 48 bytes, big-endian, UDP port 5000.** Fields: `magic` u16 = `0x5347` ("SG"), `version` u8 = 1, `source` u8 = 1..4, `number` u32 (per source, from 1), `time` u32, 32 bytes of samples, `CRC-32` u32 of the first 44 bytes; `crc32_ieee` (known answer of `"123456789"` = `0xcbf43926`) is given. 50 records a second in all. Some arrive twice: a sensor repeats a record between 40 and 200 ms later, up to 200 ms. Some are spoiled: CRC wrong, version 2 (with CRC recomputed so only version is wrong), or length 47 or 49 instead of 48.

**D3. Stream, both directions, TCP port 502.** Frame = `length` u16 big-endian (bytes that follow), `type` u8, `body` of `length - 1` bytes. S to client: `DATA` (1), body is the first 44 bytes of the datagram (`magic..samples`), 47 bytes on the wire; `LOST` (2), body u32 = how many records this client has missed since the frame before this one, 7 bytes on the wire. Client to S: `HELLO` (16), body one byte mask (bit 0..3 = sources 1..4), 4 bytes on the wire; `PING` (17), empty body, 3 bytes on the wire every 500 ms. A client sends HELLO when it connects and may send HELLO again on the same connection to replace its mask. P sends some HELLOs in two TCP segments 100 to 300 ms apart (cut after 2 or 3 of the 4 bytes) and some PINGs glued to the next frame (PING plus HELLO mask change in one segment). A design must treat TCP as a byte stream: one recv may hold a partial frame, one frame, or two frames.

**Measured socket rules on the twin** (`factory/spikes/stream-probe/README.md`): the peer receive window is 4096 bytes (`README.md:19`); a client that has read 1248 bytes of 48-byte records and stops takes 5344 bytes in all before EAGAIN, the last accepted piece is 16 of 48 bytes (`README.md:19-20`, brief CALIBRATION); a non-blocking `zsock_send` returns the part that fits once, then EAGAIN (`README.md:20`); a blocking send returns the part that fits, then waits 10.0 s and returns -1 with errno 105 ENOBUFS (`README.md:20`); the stack has 8 network contexts: 1 UDP, 1 listening, 6 clients, so seven connections without a close serve six and refuse the seventh (`README.md:22,36`); keepalive exists (idle, interval, count) but does not notice an application that hangs on a healthy stack (`README.md:22-23`); at most 4 datagrams back to back stay intact on the Ethernet model (`README.md:23`). The host model implements these rules on a small socket interface (`poll`, `send`, `recv`, `accept`, `close`): `send(data, 0)` blocks only when the peer window is full, returns a partial count when some bytes fit, and times out at 10 000 000 us with errno 105; `send(data, MSG_DONTWAIT)` returns a partial count or -1 EAGAIN; the receive buffer holds 4096 unread bytes and reading frees window immediately; a listening socket has at most 6 open server-side contexts. S has a receive pool of 14 packets (Zephyr's default `NET_PKT_RX_COUNT`): each datagram waiting in the UDP socket and each unread TCP segment from P holds one. While it is full, everything that arrives at S is lost: a datagram for good; a HELLO, PING, SYN, FIN or window update arrives again 200 ms after the pool has room. The model is event-driven, with no fixed time step; `poll` timeouts are design choices, not a simulation clock. Accepted designs include event-driven `poll` and a loop that sleeps 10 or 40 ms and then looks at every socket without waiting (`poll(..., 0)`), in both handling orders (datagrams first, clients first), and one that sends 5 ms after it has read the datagrams while its looks stay 40 ms apart; each look design starts at a phase drawn for each run in [0, period) and each of its sleeps lasts 0.5 to 1.0 ms longer than asked; the judge treats any action up to `REACT_US = 50 000 us` late as acceptable.

**The plan.** `CL_SEED` (here `seed`) draws the source order (a permutation of 1..4 in every 80 ms), which slots are spoiled and of which kind, which are repeats and their delays, every connection's lateness (0..19 ms after its slot), mask, first HELLO (60..150 ms after the connect), HELLO split (100..300 ms) and glued PING+HELLO mask change, the slow client's stop-read and resume times (stop is 2.0 s, stall 5..12 s drawn), the silent client's stop-frames time (1.5 s), the fifth connection (0.1 s after the slow client stops reading), and eight transient connections after the silent window (starting 4.5 s after stop-frames, 0.75 s apart: 0.55 s connection and a 200 ms gap). The firmware never sees the seed. Every seed has split HELLOs, glued mask changes, spoiled records of all three kinds, repeats including one across a reconnect, a slow stall, a silent stop, a fifth connection and at least ten served connections. Every close-to-next-connect gap is at least 200 ms. The repeated record across a reconnect arrives 140 ms after the close and 60 ms before the next connect (that connection is on time and says HELLO 60 ms later, unsplit), and its repeat 185..200 ms after the original (at least 60 ms after the new HELLO completes, within the sensor's 200 ms repeat bound). A HELLO at a glued time is sent once, in the PING+HELLO segment.

**The constants** (every constant carries its source; D9):

| Constant | Value | Source |
|---|---|---|
| datagram length, fields, magic, version, 32 samples | 48 bytes, big-endian, `0x5347` | given by the statement (D2) |
| ports | UDP 5000, TCP 502 | given by the statement (D2, D3) |
| sensor rate; slot | 50 records/s in all; 20 000 us | given by the statement (D2) |
| repeat delay | 40..200 ms (up to 200 ms) | given by the statement (D2) |
| frame lengths | DATA 47, LOST 7, HELLO 4, PING 3 bytes | given by the statement (D3) |
| HELLO split delay; PING period | 100..300 ms; 500 ms | given by the statement (D3) |
| first HELLO after connect (a split one: its first part) | 60..150 ms | given by the statement (D3) |
| S's receive pool; a lost TCP arrival comes again | 14 packets; 200 ms after room | pool: Zephyr default, seen on the twin (`sg04`); 200 ms assumed |
| peer receive window | 4096 bytes | measured, `stream-probe/README.md:19` |
| blocking send wait; errno | 10 000 000 us; 105 ENOBUFS | measured, `stream-probe/README.md:20` |
| network contexts; client contexts | 8 (1 UDP + 1 listen + 6 clients) | measured, `stream-probe/README.md:22,36` |
| one-way switch delay | 300 us (200..500 us) | measured, `stream-probe/README.md:33` |
| maximum safe burst | 4 datagrams back to back | measured, `stream-probe/README.md:23,41` |
| max concurrent clients; fifth close limit | 4; 500 000 us | given by the statement (D5d) |
| slow stall duration; latency limit; reaction time | 5..12 s; 60 000 us; 60 000 us | given by the statement (D5a, D4, R6); `REACT_US` |
| queue depths accepted; catch-up age / newest / live | 16 and 64; 64 records (+4 judged) / newest 16 (at least 12 judged) / 500 ms | given by the statement (D5b, D7) plus reaction slack 4 records |
| silent close window | 3 000 000..4 000 000 us after last client frame (judged 5 ms before to 60 ms after) | given by the statement (D5c); bench allowance in `evaluate` |
| minimum connections served a run | 10 | given by the statement (D4) |
| run caps | L1 25 s, L2 45 s | given by the statement (D9) |
| STAMP period | 100 000 us, the model's own clock | given by the labkit contract |
| plan/client action times | slow stop 2.0 s, silent stop 1.5 s, fifth 2.1 s, transients 6.0 s+0.75 s steps, each connect 0..19 ms late, close-to-connect gap >= 200 ms | assumed, step 1 measures the twin's reaction and the cost; chosen > 2*REACT_US from every other event (R-g) |

**The log and capture.** Capture: `MODEL` (level, seed), `STAMP` every 100 ms, `UDP` (time, src, num, raw bytes), `TCP` (time, direction, source port, destination port, flags, sequence, payload bytes; `FA`/`RA` for close/refusal), `END`. P log: `SENSOR` (time, src, num, kind good/dup/bad, reason), `CONNECT`/`CONNECT_RESULT`, `SEND` (HELLO PART1/PART2/HELLO/GLUED/PING), `STOP_READ`, `RESUME_READ`, `STOP_FRAMES`, `CLOSE`, `EOF`, `STACK_ALIVE`, `RECV` (DATA src/num at read time), `RECV_LOST` (count), `STAMP`, `END`. S's own log is never judged.

## 3. Interface and requirements

| # | L | Requirement | Limit |
|---|---|---|---|
| R1 | 1 | a datagram is accepted exactly when it is 48 bytes, magic `0x5347`, version 1, source 1..4 and CRC-32 of the first 44 bytes matches; spoiled datagrams are never forwarded | exact |
| R2 | 1 | every S to client byte stream parses into whole valid frames (DATA 47 bytes, LOST 7 bytes) with no torn, merged or trailing bytes; every planned served connection gets output | exact |
| R3 | 1 | a DATA frame carries only a source in the connection's current mask (at most REACT_US after a HELLO the old mask is also allowed), and no DATA precedes a complete HELLO, also in a split HELLO; a later HELLO replaces the mask | exact |
| R4 | 1 | for an always-reading client, every good record whose first arrival is while it is subscribed and is not optional is delivered once, in order per source (and in arrival order); optional records may be delivered or not; no record arrives before subscription or twice | exact |
| R5 | 1/2 | spoiled datagrams and repeated sensor records are never forwarded as DATA; no DATA is a record whose first arrival was before subscription or a repeat, except an optional record near a HELLO completion that the new mask allows | exact |
| R6 | 1/2 | a good record's DATA reaches an always-reading client (last byte on the switch capture) at most 60 000 us after its sensor frame; the same for the slow client 500 ms after it resumes | 60 ms |
| R7 | 1/2 | at least ten planned connections are served a run; clients that close and reconnect get fresh masks and no stale data; sockets are closed so 6 contexts do not run out; DATA up to REACT_US after a client's close is no fault | exact, 10 |
| R8 | 2 | a slow client that stops reading for 5..12 s is not closed; after it resumes, the first DATA after the LOST is at most 64 records old (+4 judged slack), at least the newest 16 records from before resume arrive (at least 12 judged), and 500 ms after resume every delivered record is live (60 ms) | 64, 16, 500 ms, 60 ms |
| R9 | 2 | in each gap of a slow/any client stream a LOST frame stands with a count equal to the missing records between the frames for some choice of the optional records (so the count may sit between the required missing and required+optional missing); received DATA + reported LOST accounts for all required records and no more than all allowed ones; LOST is positive and only where a gap is | exact over optional choices |
| R10 | 2 | a slow client is kept open through its stall; a silent client whose application frames stop for 3 s is closed between 3.0 and 4.0 s after its last client frame (judged 2.995..4.06 s) even though its stack still answers keepalive | 3.0..4.0 s |
| R11 | 2 | at most four clients are served at once; a fifth connection is closed within 500 000 us without disturbing the four; after the silent client is closed, the next client is served | 500 ms |
| R12 | 1/2 | the run ends by itself within the cap (L1 25 s, L2 45 s) on the model's own clock; trusted lines MODEL/END/STAMP/sensor/CONNECT exist | 25 s, 45 s |
| R13 | 1/2 | the pure functions pass the host suite on their judged corners | exact |
| R14 | 1/2 | the verdict rests on the switch capture and P's log alone, never S's console | exact |
| R15 | 1/2 | the server uses Zephyr sockets (`zsock_poll`/threads, `zsock_send`, `zsock_recv`, `zsock_accept`, `zsock_close`) with non-blocking sends or threads; keepalive may exist but does not decide application silence | exact |

**Free:** event loop with `zsock_poll` or one thread per client; non-blocking sends or blocking sends with retry on errno 105; poll timeout (event-driven up to 40 ms: any design that reacts within the 60 ms limit; a look design that sends after a delay counts that delay into its period); queue depth 16 or 64; where the partial head record is held (the model keeps one in-flight partial record plus the waiting queue; a design may keep it in the queue head without counting it against the waiting depth); LOST sent as a queued marker at the drop or accumulated and sent before the next DATA when the client can take it; how a HELLO mask change is applied; parser structure; repeat filter as a set or a bounded table (the run has < 1000 records); whether the FIFO is an array or linked list; close order on EOF.

**The statement must say** (learnt from the host model): the exact datagram fields, byte order, CRC-32 polynomial and that CRC covers the first 44 bytes; the three kinds of spoiled datagram; the frame bytes and lengths; the ports; that TCP is a byte stream so a HELLO may arrive in two segments and a PING glued to the next frame in one segment, and HELLO may be sent again with a new mask; that a client sends its first HELLO 60 to 150 ms after it connects; that a receive pool of 14 packets holds what nobody has read, and when it is full the board is deaf, also to window updates; the 4096-byte window, the partial send return and the 10.0 s blocking wait with errno 105 and the 6 client contexts; the queue bound and drop-oldest rule, that a partially sent head record still completes and its gap is reported after it, and the exact LOST definition (count since the frame before, one gap one count, consecutive LOST frames add); the slow client's 5..12 s stall and that it is not closed; the catch-up numbers 64 / newest 16 / 500 ms live; the silent rule measured on application frames (HELLO/PING), closed 3.0..4.0 s after the last frame although the stack answers keepalive; four concurrent clients, fifth closed within 500 ms without disturbing others, next served after a silent close; 60 ms latency measured from the sensor's frame on the switch to the last byte of the DATA frame on the switch; at least ten connections a run; run caps; the pure function corners and that the host suite judges nothing beyond them; and the reaction sentence: "A good record that reaches the switch within 60 ms before or after a HELLO completes, or within 60 ms before a client closes, the server closes, or the run ends, may be delivered or not; both answers are accepted."

## 4. Stimulus

`draw(level, seed)` in [`gate.py`](gate.py) is deterministic (random.Random seeded from seed and level). Situations are built into every seed; clients and sensors act at absolute times from connect or from the plan, separated from each other by at least `REACT_US = 60 ms` (or 2*REACT_US for a close and the next connect) or covered by the optional-record window, so a correct slower design never misses one (R-c, R-g).

| Guarantee | L1 | L2 |
|---|---|---|
| duration; cap | 9.6 s; 25 s | 12.5..16.0 s; 45 s |
| sensor slots / good records | 475 slots / 426..459 good | 620..794 slots / 560..756 good |
| connections planned / served | 16 / 16 | 13 (12 served, fifth closed) |
| masks | drawn 1..14; c1_0 mask 15 | h0 mask 15 then glued change to 3; others 1..14 |
| split HELLO / glued PING+HELLO | 4 / 2 | 4 / 1 |
| spoiled crc / version / length | 3 + drawn 2.5 % | 3 + drawn 2.5 % |
| repeats (incl. one across reconnect) | 2 + drawn + special | 2 + drawn + special |
| close-to-next-connect gap | 200..219 ms | 200..219 ms |
| slow stall (stop at 2.0 s) | - | 1, 5..12 s drawn; mask 7/11/13/14 (3 sources) so the stall always exceeds window+queue 64 |
| silent stop frames (1.5 s) | - | 1 |
| fifth connection (2.1 s) | - | 1 |
| transient reconnects after silent window | - | 8 (6.0 s..11.8 s, 0.75 s apart), masks of two sources or more (the fifth, which repeats a record of source 1: source 1 and maybe 2), a split HELLO complete by 250 ms after the connect |

**Why these situations always arise with every correct design:** the slow client stops at a fixed 2.0 s and resumes 5..12 s later, with a three-source mask at 50 records/s so at least 150 records arrive during the stall while the peer window holds at most 87 frames and the largest queue holds 64: every correct bounded design drops and must report, and a queue of 8 or an unbounded queue differs. The silent client's last PING is at about 1.36 s (frames stop at 1.5 s); the next connection starts at 6.0 s, after the latest allowed close (about 5.4 s), and a server that looks only every 60 ms delays the close by 60 ms at most. The fifth connects at about 2.1 s when h0, h1, slow and silent are all active. Every connection closes at least 200 ms before the next one connects, so a server that reacts within 60 ms always closes the old one first. The reconnect repeat has its original 140 ms after the close and 60 ms before the next connect; its repeat 185..200 ms later, at least 60 ms after the new HELLO completes, so a filter reset at connect forwards it. The reconnect masks include the repeated source, and the forced bad records (slots 22, 25, 28 = 460, 520, 580 ms) come after a mask-15 client has subscribed (by 0.37 s) and before its mask change (1.85 s in L1, 0.70 s in L2). **R-b:** a missing MODEL/END/STAMP/planned SENSOR/CONNECT/CONNECT_RESULT or a capture sensor datagram that differs from the plan is **void**; an absent DATA, LOST, close or expected client action is a **failure**. **R-d:** every mutant fails on every seed; **R-e** all rows run on seeds 1..1000 and 50001..51000. **R-g:** the pair of events closer than REACT_US are a record and a HELLO completion, or a record and a close/end; `evaluate` accepts either answer there (the record is optional, counted in `situations` as `optional records`; smallest count in section 6). No other planned pair has two right answers.

## 5. Levels, checks and evidence

`gate.evaluate(capture, client_log, plan)` reads the switch capture, P's log and the plan only, never S's console. Checks (weight):

| Check | L | W | Req | The line that proves it | Positive condition | The cheapest fake | The row that shows it fails |
|---|---|---:|---|---|---|---|---|
| `framing` | 1/2 | 3 | R2 | reassembled S->client TCP stream parsed into whole frames, no trailing bytes; a served connection has frames (no `TASKERR` line is read) | every connection; every frame 47 or 7 bytes | send raw record bytes, a torn short send, a wrong length field | `data_includes_crc`, `length_little_endian`, `send_short_as_all`, `silent` |
| `selection` | 1/2 | 3 | R3 | DATA source against the mask of the latest complete HELLO (old mask also allowed for REACT_US after a HELLO); no DATA before HELLO completes; no DATA at all if none | every DATA frame | ignore mask, invert mask, send before HELLO | `mask_ignored`, `mask_inverted`, `subscribed_before_hello`, `lost_for_everything` |
| `complete` | 1/2 | 3 | R4 | DATA keys against required good records first seen while subscribed (optional records may be delivered or not); once, rising per source, all required for always-reading clients. A record that should not be there is `selection`'s or `bad-records`' | every served connection | replay last record, drop a source, duplicate | `data_from_last`, `replay_same_plan`, `no_dup_filter`, `socket_not_closed_on_eof` |
| `bad-records` | 1/2 | 2 | R5 | DATA body equals a good record's first 44 bytes and its key is in the allowed set (required plus optional). A source outside the mask is `selection`'s alone | every DATA frame | forward CRC-bad, version-bad or length-bad datagram; forward a repeat; forward a duplicate across reconnect | `bad_crc_ignored`, `bad_version_ignored`, `bad_length_ignored`, `dup_filter_reset_reconnect` |
| `latency` | 1/2 | 3 | R6 | last byte of the DATA frame on the switch capture minus the sensor `UDP` capture time of that record; P `RECV` lines are not judged; a record sent again or from before the HELLO is not timed | every record's first DATA for an always-reading client (L1 all; L2 healthy and transient), and the slow client from 500 ms after its resume | sleep 100 ms before looking; block the loop on the slow client; answer only one client | `looks_every_100ms`, `answer_one_client_only`, `answer_slow_only` |
| `reconnect` | 1/2 | 2 | R7 | `CONNECT_RESULT`, DATA per planned served connection, count >= 10; no DATA more than REACT_US after client FIN | every planned served connection | leak the socket of a dead client, never serve after reconnect, keep stale socket | `socket_not_closed_on_eof`, `parser_one_frame_per_recv`, `silent` |
| `loss-report` | 2 | 3 | R9 | LOST counts between DATA frames against missing required+optional records: a count is right if it lies between required missing and required+optional missing; received + reported accounts for all required and at most all allowed; DATA in arrival order | every gap of every connection | never send LOST, wrong count, LOST before/after the wrong records, count unsubscribed records | `lost_never_sent`, `lost_count_wrong`, `lost_before_older`, `mask_after_count` |
| `catch-up` | 2 | 3 | R8 | first DATA after LOST age in records (limit 64+4), newest 16 before resume present (at least 12), live latency 500 ms after resume on the wire, slow not closed | the slow client's stall | tiny queue, unbounded queue, drop newest, close slow | `queue_unbounded`, `queue_drop_newest`, `queue_depth_8`, `close_slow_client` |
| `silent` | 2 | 3 | R10 | capture client frames on the silent port; server FIN/RST time minus last frame time | 2 995 000 <= diff <= 4 060 000 us (3.0..4.0 s with 5 ms early and REACT_US late allowance) | judge by keepalive (never closes), never close, close at 1 s | `silent_by_keepalive`, `silent_too_early`, `silent` |
| `full` | 2 | 3 | R11 | fifth port server FIN/RST minus connect time; existing clients not closed within 500 ms; a transient after the silent window receives DATA | fifth <= 500 ms (no slack), none disturbed, next served | serve the fifth, close an existing client, never free the silent slot | `serve_fifth`, `silent_by_keepalive`, `answer_slow_only` |
| `run-completes` | 1/2 | 1 | R12 | MODEL/END/STAMP lines and end time <= cap | every run | none (the model's lines) | `silent` (only completion passes) |

Level 1 has 6 run checks (16 points) plus `run-completes` (1) and the three contract checks build/host-tests/trusted-inputs add 1 each: 20. Level 2 has 10 run checks (28) plus `run-completes` (1) and the three contract checks: 32. **Reading order:** build, host-tests, trusted-inputs, run-completes, framing, selection, complete, bad-records, latency, reconnect, loss-report, catch-up, silent, full.

**Completion and the processor budget.** `labkit.completion`'s stamped line is `<t_us> STAMP` every 100 ms. Step 1 measures the cost of 30 virtual s on two F746 boards: 42.4, 45.6, 49.1 processor s with 1, 2, 3 clients (measured, `stream-probe/README.md:18`); step 4 sets the budget at three times the dearest accepted design (level 1 and level 2) and flies never-sleeping rows. Set in step 4: level 1 cap 25 s virtual and level 2 cap 45 s virtual, both well above the reference's 9.6 s and 12.5..16.0 s; a check that found none of its situations fails and says what was missing.

## 6. Mutants and accepted alternatives (predictions before any mutant runs in Renode)

Each row is the reference with one change. **always** fails on every seed of both bases; **sometimes** fails on a part of them; every other check passes. `test_gate.py` holds each row to these two sets on seeds 1..20; the full 1000-seed shares are printed by `gate.py`. Build, trusted-inputs and host-tests are left out.

**Level 1 (15 mutants)**

| Row | The change | always | sometimes |
|---|---|---|---|
| `no_dup_filter` | repeats are forwarded | bad-records, complete | latency |
| `dup_filter_one_deep` | filter remembers only the previous record | bad-records, complete | latency |
| `dup_filter_reset_reconnect` | filter is reset when a client connects | bad-records | complete, latency |
| `dup_filter_by_number` | filter keys on number only (sources collide) | complete | framing, reconnect |
| `parser_one_frame_per_recv` | client parser assumes one frame per recv (split HELLO lost, glued HELLO dropped) | complete, framing, reconnect, selection | |
| `mask_ignored` | forwards every source regardless of HELLO mask | selection | |
| `mask_inverted` | applies the complement of the mask | complete, selection | |
| `bad_crc_ignored` | accepts a datagram with bad CRC | bad-records | |
| `bad_version_ignored` | accepts version 2 | bad-records | |
| `bad_length_ignored` | accepts length 47 or 49 | bad-records | |
| `data_includes_crc` | DATA body includes the 4 CRC bytes (51-byte frame) | bad-records, complete, framing, latency, reconnect, selection | |
| `length_little_endian` | writes the frame length little-endian | bad-records, complete, framing, latency, reconnect, selection | |
| `socket_not_closed_on_eof` | forgets the slot on EOF but never calls `zsock_close`; contexts run out after 6 | complete, framing, reconnect | |
| `looks_every_100ms` | the loop sleeps 100 ms and then looks at every socket (over the 60 ms latency limit) | latency | complete, selection |
| `subscribed_before_hello` | a client gets every source until its first HELLO completes | selection | |

**Level 2 (15 mutants; `dup_filter_reset_reconnect`, `parser_one_frame_per_recv` and `socket_not_closed_on_eof` are level 1's and no longer repeated here; `queue_drop_newest`, `queue_depth_8` and `looks_every_100ms` are back/new)**

| Row | The change | always | sometimes |
|---|---|---|---|
| `send_short_as_all` | takes a short non-blocking send (7 of 47) as the whole frame | bad-records, catch-up, complete, framing, loss-report | |
| `blocking_send_one_loop` | one loop, blocking send to each client in turn (W-block); the datagrams it does not read fill the receive pool, and the window update is lost with them | catch-up, complete, framing, full, loss-report, reconnect, silent | latency |
| `partial_record_dropped` | when the queue is full, drops the partly sent head record from the queue | bad-records, catch-up, complete, framing, loss-report | |
| `lost_before_older` | keeps older waiting records, drops the newcomer, and puts the LOST frame before the older records | catch-up, loss-report | |
| `lost_count_wrong` | counts every drop as two | loss-report | |
| `lost_never_sent` | drops silently, never sends LOST | catch-up, complete, loss-report | |
| `queue_unbounded` | queue never bounded, no drops, no LOST | catch-up | |
| `queue_drop_newest` | when the queue is full, drops the newest arrival instead of the oldest | catch-up | |
| `queue_depth_8` | waiting queue depth 8 instead of 16 | catch-up | |
| `close_slow_client` | closes a client as soon as its queue drops | catch-up, complete, framing, loss-report | |
| `silent_by_keepalive` | judges silence by TCP keepalive (stack answers, so never closes) | complete, framing, full, reconnect, silent | |
| `silent_too_early` | closes after 1.0 s without a client frame | full, silent | |
| `serve_fifth` | allows five clients | full | |
| `mask_after_count` | counts an unsubscribed record as dropped when the queue is full | loss-report | |
| `looks_every_100ms` | the loop sleeps 100 ms and then looks at every socket | catch-up, latency, loss-report | complete, selection |
| `lost_for_everything` (red team) | reports LOST for every record and sends no DATA | bad-records, catch-up, complete, full, latency, reconnect, selection | loss-report |
| `data_from_last` (red team) | sends the previous record again instead of the new one | catch-up, complete, loss-report | selection |
| `answer_slow_only` (red team) | answers only the slow client (third connection) | complete, framing, full, latency, loss-report, reconnect | |
| `replay_same_plan` (red team) | sends a fixed record (1/1) instead of the sensor input | bad-records, catch-up, complete, latency, loss-report | selection |
| `lost_for_everything` (L1 red team) | reports LOST for every record (no DATA) | bad-records, complete, latency, reconnect, selection | |
| `data_from_last` (L1 red team) | repeats the previous record | complete | selection |
| `answer_one_client_only` (L1 red team) | answers only one of the two clients | complete, framing, reconnect | |
| `replay_same_plan` (L1 red team) | sends a fixed record | bad-records, complete, latency, selection | |

**Silent firmware (`silent`):** every check but `run-completes` fails, on every seed of both bases (L1: bad-records, complete, framing, latency, reconnect, selection; L2: the same plus catch-up, full, loss-report, silent).

**Accepted alternatives** (pass every check on 1000 of 1000 seeds of both bases)

| Alternative | Differs from the reference in | Largest sensor-to-client time | L |
|---|---|---:|---|
| `reference` | one loop `poll` (50 ms timeout, wakes on events), non-blocking sockets, depth 16, drop oldest, LOST marker queued at the drop | 300 us | 1, 2 |
| `queue64` | waiting queue depth 64 instead of 16 | 300 us | 1, 2 |
| `lost_on_take` | drops the oldest waiting record, keeps a pending loss count and sends LOST only when the client can take it (before the next DATA) | 300 us | 1, 2 |
| `thread_block` | one thread per client with blocking sends and a queue each; on errno 105 ENOBUFS after 10.0 s it retries the same remaining bytes without closing (no drawn plan gets there: Decisions bent 6) | 300 us | 1, 2 |
| `look10_udp_first` | sleep 10 ms, then poll with timeout 0 and handle datagrams before clients | 11 300 us | 1, 2 |
| `look10_clients_first` | sleep 10 ms, then poll with timeout 0 and handle clients before datagrams | 11 300 us | 1, 2 |
| `look40_udp_first` | sleep 40 ms, then poll with timeout 0 and handle datagrams before clients (still under 60 ms) | 41 300 us | 1, 2 |
| `look40_clients_first` | sleep 40 ms, then poll with timeout 0 and handle clients before datagrams | 41 300 us | 1, 2 |
| `look40_late_send` | looks 40 ms apart, DATA sent 5 ms after the datagrams were read (the next sleep is 35 ms) | 48 200 us | 1, 2 |

**Range ends and two ends together:** queue depth 16 or 64 × loop on events or looking every 40 ms × silent threshold 3.0 s in whole milliseconds or 3.9 s (8 designs) pass on seeds 1..30 of both levels (`test_range_ends_and_two_ends_together_pass`); the reference and its eight alternatives pass on seeds 1..20 in the tests and 1000/1000 seeds of both bases in the study. A design that sends late and then sleeps the full 40 ms looks every 46 ms and fails `latency` (a record waits up to 51 ms), which the statement's limit asks for. Looks start at a drawn phase, so a late look design fails by the seed or not at all; every accepted design holds at most 6 of the 14 packets of the receive pool (`test_gate.py` holds 7). **Designs that fail, and should:** `queue_unbounded`, `queue_drop_newest`, `queue_depth_8` (catch-up), `lost_count_wrong` and `mask_after_count` (loss-report), `serve_fifth` (full), `silent_too_early` (silent), `blocking_send_one_loop` (complete and its collateral row), `looks_every_100ms` (latency and collateral), each on every seed.

**Situations, smallest count in a run over 1000 seeds of each base, reference and every alternative:**

| Situation | L1 smallest | L2 smallest |
|---|---:|---:|
| split HELLO | 4 | 4 |
| glued PING+HELLO | 2 | 1 |
| spoiled crc / version / length | 1 / 1 / 1 | 1 / 1 / 1 |
| repeat record | 7 | 11 |
| mask change | 2 | 1 |
| slow stall / slow LOST frames | - / - | 1 / 1 |
| silent stop | - | 1 |
| fifth connection | - | 1 |
| connections served | 16 | 13 |
| optional records (F1/R-g) | 68 (68..74 across designs) | 44 (43..51 across designs) |

**R-g's count:** the optional-record count is the smallest over 1000 seeds of each base, for each accepted design, of the sum over connections of good records within REACT_US of a HELLO completion (old or new mask holds the source) or before a close or the run end while subscribed; the optional share of a long connection is counted separately in Margins (worst/mean) and in LOST the optional records may count either way. Every other timed situation has a single right answer. The forced spoiled records give at least one of each kind per seed (drawn spoiled slots add about 2.5 % more).

## 7. Interface the student must not change

Harness-owned, replaced before the build: P's trusted firmware, the Renode topology and switch capture script, the plan writer, `scenario.yaml`, the harness and `labkit`. Student: the firmware source (pure codec/filter/queue and server loop) and its build file. The pure API (given in the statement, with the host suite's judged corners):

```c
/* sg.h: given. sg_pure.c and sg_pure.h are plain C11: they include sg.h and the C library, no Zephyr header. */
#define SG_RECORD_LEN 48
#define SG_DATA_LEN 44
#define SG_MAGIC 0x5347
#define SG_VERSION 1
#define SG_PORT_UDP 5000
#define SG_PORT_TCP 502
#define SG_MAX_CLIENTS 4
#define SG_QUEUE_MIN 16          /* your queue holds 16 to 64 records */
#define SG_QUEUE_MAX 64
#define SG_LATENCY_US 60000
#define SG_SILENT_MIN_US 3000000
#define SG_SILENT_MAX_US 4000000
enum { SG_DATA = 1, SG_LOST = 2, SG_HELLO = 16, SG_PING = 17 };
/* static inline sg_get_be16, sg_get_be32, sg_put_be16, sg_put_be32 */

struct sg_record { uint8_t source; uint32_t number; uint8_t raw[SG_RECORD_LEN]; };
struct sg_frame  { uint8_t type; uint8_t mask; };   /* mask: HELLO only */

/* yours (sg_pure.h): struct sg_parser, sg_filter, sg_queue; all zero bytes is the empty state of each */

/* yours, pure, in the host suite */
uint32_t sg_crc32_ieee(const uint8_t *data, size_t len);
bool     sg_check_datagram(const uint8_t *raw, size_t len, struct sg_record *out);      /* out only when true */
int      sg_parser_feed(struct sg_parser *p, const uint8_t *data, size_t len,
                        struct sg_frame *out, size_t max_out);                          /* frames completed */
bool     sg_filter_seen(struct sg_filter *f, uint8_t source, uint32_t number);          /* true: seen before */
bool     sg_queue_push(struct sg_queue *q, const struct sg_record *r);                  /* true: the oldest had to go */
bool     sg_queue_pop(struct sg_queue *q, struct sg_record *r);                         /* false: empty */

/* yours, server side */
int  sg_start(void);             /* sockets or threads; 0 when ready */
void sg_serve(void);             /* serves clients until reset */
```

**Known answers of the host suite** (worked in `test_gate.py`): `crc32_ieee("123456789") = 0xcbf43926`; a 48-byte record with magic `0x5347`, version 1, source 2, number 7, time 123456 and samples 0..31 checks good; flipping byte 20 is `crc`, version byte 2 with recomputed CRC is `version`, 47 or 49 bytes is `length`, source 5 with recomputed CRC is `source` (the model names the reason, the C function does not); `data_frame` is 47 bytes, `lost_frame(5)` is 7 bytes (`00 05 02 00 00 00 05`), `hello_frame(0x0a)` 4 bytes, `ping_frame()` 3 bytes; feeding frames 1 byte at a time or in 2, 3, 7, 100 byte chunks gives the same frames and no leftover; `RepeatFilter` rejects a repeated `(source, number)` and accepts a new source with the same number; `RecordQueue(4)` pushing 0..5 drops 0 then 1 and counts 2, leaving [2,3,4,5].

**The corners of the pure functions** (the statement says each and the suite judges nothing beyond them):

| Function | Judged | Not judged |
|---|---|---|
| `sg_crc32_ieee` | the standard vector `"123456789"`, any bytes of length 0 to 64 | streaming state |
| `sg_check_datagram` | length 0..64; each header field wrong alone with the CRC recomputed; any bit of a good record flipped; sources 0, 5, 255; `out` after a good one | `out` after false, `time`, sample content |
| `sg_parser_feed` | HELLO and PING frames in any split, any number glued; a partial frame is kept for the next call; two parsers fed in turn | malformed bytes, DATA and LOST (a server never receives them), more frames than `max_out` |
| `sg_filter_seen` | first arrivals in rising order from 1, with gaps; a repeat at most 16 records of its source later; the same number of another source | a number below the highest that never came, a repeat later than that, more than 4096 numbers a source |
| `sg_queue_push/pop` | a depth of 16 to 64, which the suite finds; a push beyond it drops the oldest and says so; order; two queues used in turn | concurrent access |

## 8. Cost and build order

| Measure | Value | From |
|---|---|---|
| Host study | 1000 seeds, both levels, all rows | `gate.py --runs 1000 --jobs 3`: wall 304 s (level 1) and 698 s (level 2) for seeds 1..1000, 267 s and 733 s for 50001..51000 |
| Log lines, reference | capture 999 (L1) / 2084 (L2) entries; P log 998 / 2086 entries | host model, seed 1 |
| Virtual time | L1 9.6 s; L2 12.5..16.0 s (cap 25 / 45 s) | host model |
| Renode, estimate | 30 virtual s two F746 on two clients cost 45.6 processor s (probe README:18); L2 ~18 s virtual with P and four clients + build 25 s + host/validator 20 s ≈ 100-140 s wall, under the 180 s default | section 9 |
| Rebate | at most 4 sensor datagrams back to back (measured MAC ring, probe README:23); 50 records/s is one datagram per 20 ms slot plus repeats; no fixed time step in the model | `gate.py` draw |

| # | Build step | Proven at its end |
|---|---|---|
| 1 | Trusted board P firmware (four UDP sensors with repeats/spoiled records, TCP clients with split HELLO, glued PING+HELLO, read-stop/resume and silent stop), switch capture script, log/plan writer; smoke server; measure the assumed constants (network reaction, 30 s cost with 4 clients, capture size) and the first risk of section 9 | every assumed constant has a number and a run id; `gate.evaluate` judges the twin's capture and P log |
| 2 | Plan writer from `gate.draw`, validator from `gate.evaluate`, harness with `labkit` (`hostjudge`, `sandbox`, `completion`, `margins.json`), host suite with `accepted/` | 1000 seeds in range; a truncated capture is void; every accepted pure design passes the suite |
| 3 | Reference in C for both levels (pure functions plus loop with poll/non-blocking and a thread-per-client alternative), starters that build and fail, typed lines counted | 40 seeds a level pass; margins at least 25 % or argued counted (silent window, queue64 near its promise edge) |
| 4 | Image, statements, hints, `scenario.yaml`, `docs/`, processor budget, never-sleeping rows (polling loop, busy clock, `k_yield` loop) | reference passes, starter passes its baseline only, no answer in the participant surface |
| 5 | Mutants, alternatives and red team as C patches, matrix, `EXPECTED`, `margins.json`, gate, persona round | every row does what section 6 says at two seeds or is corrected with its cause |

## 9. Measured, assumed, unmeasured

**Measured on this twin (sg01, `factory/spikes/stream-probe/README.md`):** two `stm32f746g_disco`, fixed link, quantum 100 us, tick 2000 Hz; 30 virtual s cost 42.38, 45.63, 49.10 processor s with 1, 2, 3 clients (`README.md:18`); one-way sensor-to-client about 0.2 to 0.5 ms (`README.md:33`); peer window 4096, accepted 5344 with last piece 16 of 48, then EAGAIN (`README.md:19`); blocking send waits 10.00098 s and returns -1 errno 105 (`README.md:20`); the stack has 8 contexts (UDP + listen + 6 clients), seventh connection refused (`README.md:22,36`); keepalive idle/interval/count exists but does not notice an application that hangs on a healthy stack (`README.md:22-23`); at most 4 datagrams back to back stay intact; 8 lose frames and can swap two (`README.md:23`); D-poll and D-thread keep the fast client's largest gap at 20.001 / 20.029 ms while W-block gives 10.000891 s (`README.md:21`); capsules repeat byte for byte (`README.md:25`).

**Given by the statement:** 48-byte datagram layout, magic, version, CRC-32 IEEE, ports, 50 records/s, repeat up to 200 ms, three spoiled kinds; frame lengths and types, HELLO mask, PING 500 ms, split 100..300 ms; 4096 window, 10 s blocking wait errno 105, 6 client contexts; 4 concurrent clients, fifth closed 500 ms; 60 ms latency (reaction time REACT_US = 60 ms; the statement sentence on optional records near a HELLO completion or close); slow 5..12 s not closed; catch-up 64 / newest 16 / 500 ms live; silent close 3.0..4.0 s on application frames; at least 10 connections; run caps 25/45 s; 16/64 queues; drop oldest; LOST exact count over the optional choices.

**Assumed, step 1 measures:** the one-way delay 300 us (inside the measured 200..500 us range); the exact sensor/client plan times (2.0 s slow stop, 1.5 s silent stop, 2.1 s fifth, 6.0 s start of eight transients 0.75 s apart, close-to-connect gap 200 ms) and that a design reacts within 60 ms so situations are never missed; the 60 ms optional window around HELLO completions, closes and the run end; the cost and wall/memory of a 18 s run with P and S; the capture size and log volume; that P's bigger RX pool (256/512 buffers, window capped 4096) is enough for a slow client and four clients (probe used it for three). **What the twin cannot show:** real PHY/link negotiation, cable or switch latency, TCP congestion control beyond the fixed 4096 window, retransmission timing and loss on a real link, burst loss above 4 datagrams (probe Q6), a connection dropped by a real network reset (probe Q7), IPv6, memory exhaustion of Zephyr's heap beyond the 8 contexts, and a client that stops reading for longer than 12 s.

**The first risk is a question:** *when board S runs the reference server under four clients (one stalled 12 s, one application-silent, a fifth refused) and four sensors at 50 datagrams/s, what are the worst latency from the sensor's frame to the fast client's read, the number of lost/short sends, the 30 s processor cost and the peak memory, and is P's receive pool still enough to keep the fast client live?* If the latency exceeds 60 ms after transport and scheduling on the twin, or S's stack needs more than 6 client contexts or more buffers than the base configuration grows, the latency limit or the context rule must change before step 2. A second question: does the switch capture preserve the exact byte and time of every partial send so `evaluate` can judge framing and LOST gaps on the twin as it does on the host model?

## Margins

Limits from the statement, reference worst over seeds 1..1000 and 50001..51000 of both levels; margin is `(limit - worst) / limit` for a max and `(worst - limit) / limit` for a min, against the limit `evaluate` actually judges (shown beside the statement's number where a reaction allowance was added). The complete numbers are printed by `gate.py --runs 1000`; the table below is from the study, the worse of the two bases where they differ.

| Quantity | Limit | Reference worst | Margin | Accepted design nearest to it | Its margin | Nearest natural design outside |
|---|---:|---:|---:|---|---:|---|
| latency sensor frame to DATA last byte on switch | 60 000 us | 300 us | 99.5 % | `look40_late_send` 48 200 us (look40 designs 41 300 us: 31.2 %) | 19.7 % | `looks_every_100ms` ~100 ms; a late send without the shorter sleep ~51 ms |
| catch-up first DATA after LOST age | 64 records (judged 68 = 64+4) | 15 | 77.9 % | queue64 63 | 7.4 % | `queue_unbounded` no LOST; backlog > 68 records |
| catch-up newest 16 missing records | at most 4 missing (at least 12 of 16) | 0 missing | exact | look40 designs 3 missing of 4 allowed | 25 % | `queue_depth_8` misses 8 |
| silent close after last frame, judged window | 2 995 000..4 060 000 us (3.0..4.0 s with 5 ms early / 60 ms late allowance) | 3 500 700..3 519 700 us | 16.9 % / 13.3 % | `look40_late_send` 3 573 824 us | 17.7 % / 12.0 % | `silent_too_early` 1.0 s; `silent_by_keepalive` never |
| fifth client closed | 500 000 us (no slack) | 0 us | 100 % | look40 designs up to 41.7 ms | 91.7 % | `serve_fifth` never closed |
| run virtual time L1 / L2 | 25 s / 45 s | 9.6 s / 16.0 s | 61.6 % / 64.5 % | same | same | a design that never ends fails `run-completes` |
| connections served | at least 10 | 16 (L1) / 13 (L2) | counted exact | same | same | `socket_not_closed_on_eof` 6 |
| optional records share of a long connection | reported (mean under 25 % guideline) | 60.0 % L1 / 7.5 % L2 (means 22.6 % / 2.1 %) | L1 worst on a low-mask connection of few records | same | same | a judge that makes every record optional |

The silent window 3.0..4.0 s cannot hold 25 % of both bounds at once: the best point is 3.4286 s with 14.3 % of both bounds; the reference closes at about 3.51 s. The range end at 3.0 s in whole milliseconds rides the 5 ms early allowance. The latency margin of the slowest accepted designs is under a quarter in one design: a 40 ms look has 31.2 % and a late send 19.7 % of the 60 ms limit, which is the statement's. The `queue64` range end sits at up to 63 of 68 records because the statement promises queue depth 64 and the judge adds the 4-record reaction slack; the look designs use up to 3 of the 4 records of the newest-16 slack. The optional share is counted on seeds 1..1000 over the reference's connections of at least 0.9 s (16000 in level 1, 4000 in level 2): a client is subscribed 60 to 170 ms less than it is connected, and a level 1 connection with few sources can be owed less than half of its records. It is over 45 % on 32 of the 16000 connections of level 1. `test_gate.py` holds the share under 45 % on seeds 1..20 and its mean under 25 %. LOST gaps accept any count between required missing and required plus optional missing, which is never wider than the optional share of a connection.

## Decisions bent

1. **D1, capture as structured records; RECV lines not judged.** In `gate.py` capture and P log are lists of structured tuples rather than text lines, to keep the 1000-seed study inside its wall limit; the fields and times are those of the future twin's `<t_us> KIND ...` lines and `evaluate` reads only those two streams and the plan. P's `RECV` and `RECV_LOST` lines stay in the log and are not judged: latency is measured on the capture (sensor UDP frame to last DATA byte on the switch). The twin writes lines. `evaluate` reads no `TASKERR` line; a design exception leaves what the design owed absent, and `test_gate.py` fails an accepted design that raised.
2. **D3, HELLO may repeat.** The protocol says a client sends HELLO with a mask; to exercise "some PINGs glued to the next frame" without two connections, a HELLO may be sent again on the same connection and replaces the mask. The statement says so; `selection` and `complete` follow the latest complete HELLO.
3. **D4, order across sources.** The model requires DATA in arrival order across sources (which implies order per source), because LOST counts records across all subscribed sources since the frame before; the statement asks for arrival order.
4. **D5a, the queue and the partial head.** The measured probe code keeps a partially sent head and drops the newcomer, which makes the queue hold the *oldest* records and fails "at least the newest 16 arrive" every seed. The reference and accepted designs keep the partial head **in flight** (it is not counted against the waiting depth, or the oldest **waiting** record behind it is dropped) and drop the oldest waiting record, so the newest 16 (or 64) arrive after the LOST and the first DATA after LOST is 15 (or 63) records old. The statement says this; `lost_before_older`, `queue_drop_newest` and `queue_depth_8` are the natural wrong choices.
5. **D5b, slow mask and stall volume.** The slow client's mask is drawn from the three-source masks 7/11/13/14 and its stall is 5..12 s, so at least about 150 records arrive during the stall while window+queue64 is 151 at most; without this a short stall with a one-source mask fits in window+64 and an unbounded queue would be indistinguishable from a bounded one.
6. **D5c/D7, blocking send and 5..12 s stops.** A blocking send returns part, then waits 10.0 s and returns -1 errno 105. A thread-per-client design with blocking sends is accepted and may treat errno 105 as a retry of the same remaining bytes; the statement allows this and does not forbid blocking sends. No drawn plan reaches errno 105: the slow client's window takes about 2.5 s to fill after it stops reading, so a stall of at most 12 s blocks a send for at most about 9.5 s (`thread_block` saw none in 100 plans with a 12 s stall), and a design that closes on errno 105 is not caught. The one-loop blocking design goes deaf: nobody reads the datagrams, they fill the receive pool of 14, and everything that comes after is lost, the window update too (`blocking_send_one_loop`).
7. **D5d, four clients against 6 contexts.** The stack has 6 client contexts measured; the statement limits the application to four concurrent clients and requires the fifth connection closed within 500 ms. A design that allows 5 (`serve_fifth`) is caught by `full`; the model still serves six in the raw socket calibration (six contexts available, seventh refused), so the pool rule is tested separately from the application limit.
8. **R-g / F1, reaction time and optional records.** `REACT_US = 60 000 us` is R6's limit: two events less than REACT_US apart may be handled in either order. A good record whose first arrival is within REACT_US before or after a HELLO completion is optional if the old or the new mask (none = 0) holds its source; a good record whose first arrival is within REACT_US before or after a close (client or server) or before the end of the run while subscribed is optional; `selection` allows a source of the old mask until REACT_US after a HELLO; DATA up to REACT_US after the client's close is no fault; DATA before the HELLO completes stays a fault, also for a split HELLO. LOST counts are accepted when the count in each gap lies between the required missing and required+optional missing records (a per-gap range check, not a subset search), and received + reported accounts for all required and at most all allowed records. One statement sentence carries this for the student. Counted in `situations` as `optional records`.
9. **D6, red team rows.** The cheap fakes are rows: `lost_for_everything`, `data_from_last`, `answer_slow_only`/`answer_one_client_only`, `replay_same_plan`, plus the mutant `lost_never_sent`; each fails its check set on every seed of both bases.
10. **D8, mutant count.** Level 1 has 15 mutants and level 2 has 15, plus 4 red-team rows a level and the silent firmware. `looks_every_100ms` is new in both levels (a student loop that sleeps 100 ms before looking; fails `latency` and collateral checks). Level 2 adds `queue_drop_newest` and `queue_depth_8` and drops `dup_filter_reset_reconnect`, `parser_one_frame_per_recv` and `socket_not_closed_on_eof` because level 1 already has them and the 30-minute study limit counts every row; the three remaining level-1 candidates `silent_never`, `no_dup_filter`, `mask_ignored` are covered by level-1 rows and the silent firmware. `queue_unbounded` remains.
11. **F2, plan separated by reaction time.** Every close-to-next-connect gap is 200..219 ms (L1 connection slots 1.15 s apart; L2 transient slots 0.75 s apart; each connect 0..19 ms after its slot); the record repeated across a reconnect arrives 140 ms after the close and 60 ms before the next connect, and its repeat 185..200 ms after the original (at least 60 ms after the new HELLO completes). L1 end is 9.6 s, L2 12.5..16.0 s, under the 25/45 s caps.
12. **F3, silent and full tolerances.** `silent` judges 2 995 000..4 060 000 us (5 ms early for a server storing whole milliseconds and REACT_US late); `full` keeps 500 ms with no slack.
13. **F4, catch-up allowances.** `catch-up` accepts first DATA after LOST up to 64+4 records old and at least 12 of the newest 16 arrived before resume (4 = the most records a window of REACT_US can hold, one every 20 ms); live latency from 500 ms after resume stays 60 ms measured on the switch.
14. **F5, TASKERR not judged.** `evaluate` no longer reads `TASKERR`; a design that raises is a server that stopped whose owed DATA/LOST/closes are absent; `test_gate.py` asserts no accepted design raised.
15. **F6, latency on the capture.** For healthy and transient clients every DATA frame on the switch is checked against its sensor UDP frame; for the slow client only DATA from 500 ms after its resume; P `RECV` lines are not judged.
16. **F7, accepted designs and range ends.** Accepted designs are `reference`, `queue64`, `lost_on_take`, `thread_block`, `look10_udp_first`, `look10_clients_first`, `look40_udp_first`, `look40_clients_first`, `look40_late_send`; range ends and two ends together (queue 16/64 x loop event/look40 x silent 3.0 ms/3.9 s, 8 designs) pass 30 seeds a level in `test_gate.py`.
17. **One fault, one check (review of `sg03`).** A record from a source outside the mask fails `selection` alone, a spoiled or repeated one `bad-records`, a missing or doubled one `complete`; a record sent again is not timed by `latency`. Before, a server that ignores the mask lost 8 of 20 points in three checks for one mistake. Test `test_one_fault_turns_one_check_red`. The change only takes failures away, so a design that passed before passes now; that every mutant is still caught on every seed is shown anew: 15 of 15 and 15 of 15 on 1000 seeds of each base with this judge (1 January 2027), the reference and the eight alternatives pass all of them, and both bases give the checks of section 6.
