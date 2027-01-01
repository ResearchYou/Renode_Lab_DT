# StreamGate: a telemetry gate whose slow TCP client must not hurt the others (design spec)

Branch `dev/stream-spec`; candidate C10 (StreamGate) of [`../CANDIDATES-S3.md`](../CANDIDATES-S3.md). Status: spec, **not ready to build from**: the judge fails right servers that look once a millisecond instead of waking at once (records beside a HELLO or a close have no single right answer; review of 1 Jan 2027, repair `sg03`). Two `stm32f746g_disco` boards, fixed link, quantum 100 us, tick 2000 Hz (measured in the probe, section 9). Host model [`gate.py`](gate.py) (standard library only), tests [`test_gate.py`](test_gate.py). Numbers are from `python gate.py --runs 1000` (seeds 1..1000) and `--first 50001` (seeds 50001..51000), `--jobs 2`; the wall seconds are in section 8. No model, harness or reference of the scenario has flown in Renode: every verdict below is the host model's, and every constant not marked measured is assumed until build step 1 measures it.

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
| server loop, poll, accept, client read/HELLO/PING, mask | 45 | 15 (silent timer, fifth slot) |
| per-client queue, partial send loop, LOST markers, close | 50 | 35 (slow queue bound, LOST exact gaps, catch-up) |
| sum / +20 % | 181 / **217** | 95 / **114** |
| total | **≤ 250** | **≤ 203** |

Both under 250. Step 3 counts the real C; if level 2 is under 60 typed lines from its own starter the starter gives only stubs, which is not the case here.

## 2. Topology, the plant and the bench

```
  plan (seed) --> trusted board P (four UDP sensors, all TCP clients)
                    UDP 48-byte records -> S:5000        TCP client frames -> S:502
                    UDP/TCP on the switch <------------- S:502 DATA/LOST frames --- board S (student)
                    P console log (sensor and client actions, read frames, time)
  switch capture of every frame, with Renode's time; S's TCP payload per connection reassembled
  from capture, retransmissions removed
```

**D1. Two machines.** Board S is the participant's; board P is trusted firmware (written in build step 1) that plays four sensors and all clients after the drawn plan. The evidence is the capture of every frame on the switch with Renode's time and P's console log (what each client and sensor did, when). S's console is shown, never judged. The host model represents both as structured records: capture entries `MODEL`, `STAMP`, `UDP`, `TCP`, `END`; P log entries `MODEL`, `STAMP`, `SENSOR`, `CONNECT`, `CONNECT_RESULT`, `SEND`, `STOP_READ`, `RESUME_READ`, `STOP_FRAMES`, `CLOSE`, `EOF`, `STACK_ALIVE`, `RECV`, `RECV_LOST`, `END`. The future C#/Zephyr bench writes the same fields as text lines with time in us; `evaluate(capture, client_log, plan)` reads only those two streams and the plan.

**D2. Datagram, 48 bytes, big-endian, UDP port 5000.** Fields: `magic` u16 = `0x5347` ("SG"), `version` u8 = 1, `source` u8 = 1..4, `number` u32 (per source, from 1), `time` u32, 32 bytes of samples, `CRC-32` u32 of the first 44 bytes; `crc32_ieee` (known answer of `"123456789"` = `0xcbf43926`) is given. 50 records a second in all. Some arrive twice: a sensor repeats a record between 40 and 200 ms later, up to 200 ms. Some are spoiled: CRC wrong, version 2 (with CRC recomputed so only version is wrong), or length 47 or 49 instead of 48.

**D3. Stream, both directions, TCP port 502.** Frame = `length` u16 big-endian (bytes that follow), `type` u8, `body` of `length - 1` bytes. S to client: `DATA` (1), body is the first 44 bytes of the datagram (`magic..samples`), 47 bytes on the wire; `LOST` (2), body u32 = how many records this client has missed since the frame before this one, 7 bytes on the wire. Client to S: `HELLO` (16), body one byte mask (bit 0..3 = sources 1..4), 4 bytes on the wire; `PING` (17), empty body, 3 bytes on the wire every 500 ms. A client sends HELLO when it connects and may send HELLO again on the same connection to replace its mask. P sends some HELLOs in two TCP segments 100 to 300 ms apart (cut after 2 or 3 of the 4 bytes) and some PINGs glued to the next frame (PING plus HELLO mask change in one segment). A design must treat TCP as a byte stream: one recv may hold a partial frame, one frame, or two frames.

**Measured socket rules on the twin** (`factory/spikes/stream-probe/README.md`): the peer receive window is 4096 bytes (`README.md:19`); a client that has read 1248 bytes of 48-byte records and stops takes 5344 bytes in all before EAGAIN, the last accepted piece is 16 of 48 bytes (`README.md:19-20`, brief CALIBRATION); a non-blocking `zsock_send` returns the part that fits once, then EAGAIN (`README.md:20`); a blocking send returns the part that fits, then waits 10.0 s and returns -1 with errno 105 ENOBUFS (`README.md:20`); the stack has 8 network contexts: 1 UDP, 1 listening, 6 clients, so seven connections without a close serve six and refuse the seventh (`README.md:22,36`); keepalive exists (idle, interval, count) but does not notice an application that hangs on a healthy stack (`README.md:22-23`); at most 4 datagrams back to back stay intact on the Ethernet model (`README.md:23`). The host model implements these rules on a small socket interface (`poll`, `send`, `recv`, `accept`, `close`): `send(data, 0)` blocks only when the peer window is full, returns a partial count when some bytes fit, and times out at 10 000 000 us with errno 105; `send(data, MSG_DONTWAIT)` returns a partial count or -1 EAGAIN; the receive buffer holds 4096 unread bytes and reading frees window immediately; a listening socket has at most 6 open server-side contexts. The model is event-driven, with no fixed time step; `poll` timeouts are design choices, not a simulation clock.

**The plan.** `CL_SEED` (here `seed`) draws the source order (a permutation of 1..4 in every 80 ms), which slots are spoiled and of which kind, which are repeats and their delays, every connection's time, mask, HELLO split (100..300 ms) and glued PING+HELLO mask change, the slow client's stop-read and resume times (stop is 2.0 s, stall 5..12 s drawn), the silent client's stop-frames time (1.5 s), the fifth connection (0.1 s after the slow client stops reading), and eight transient connections after the silent window (starting 4.5 s after stop-frames, 0.6 s apart). The firmware never sees the seed. Every seed has split HELLOs, glued mask changes, spoiled records of all three kinds, repeats including one across a reconnect, a slow stall, a silent stop, a fifth connection and at least ten served connections.

**The constants** (every constant carries its source; D9):

| Constant | Value | Source |
|---|---|---|
| datagram length, fields, magic, version, 32 samples | 48 bytes, big-endian, `0x5347` | given by the statement (D2) |
| ports | UDP 5000, TCP 502 | given by the statement (D2, D3) |
| sensor rate; slot | 50 records/s in all; 20 000 us | given by the statement (D2) |
| repeat delay | 40..200 ms (up to 200 ms) | given by the statement (D2) |
| frame lengths | DATA 47, LOST 7, HELLO 4, PING 3 bytes | given by the statement (D3) |
| HELLO split delay; PING period | 100..300 ms; 500 ms | given by the statement (D3) |
| peer receive window | 4096 bytes | measured, `stream-probe/README.md:19` |
| blocking send wait; errno | 10 000 000 us; 105 ENOBUFS | measured, `stream-probe/README.md:20` |
| network contexts; client contexts | 8 (1 UDP + 1 listen + 6 clients) | measured, `stream-probe/README.md:22,36` |
| one-way switch delay | 300 us (200..500 us) | measured, `stream-probe/README.md:33` |
| maximum safe burst | 4 datagrams back to back | measured, `stream-probe/README.md:23,41` |
| max concurrent clients; fifth close limit | 4; 500 000 us | given by the statement (D5d) |
| slow stall duration; latency limit | 5..12 s; 50 000 us | given by the statement (D5a, D4) |
| queue depths accepted; catch-up age / newest / live | 16 and 64; 64 records / newest 16 / 500 ms | given by the statement (D5b, D7) |
| silent close window | 3 000 000..4 000 000 us after last client frame | given by the statement (D5c) |
| minimum connections served a run | 10 | given by the statement (D4) |
| run caps | L1 25 s, L2 45 s | given by the statement (D9) |
| STAMP period | 100 000 us, the model's own clock | given by the labkit contract |
| plan/client action times | slow stop 2.0 s, silent stop 1.5 s, fifth 2.1 s, transients 6.0 s+0.6 s steps | assumed, step 1 measures the twin's reaction and the cost; chosen > 0.5 s from every other event (R-g) |

**The log and capture.** Capture: `MODEL` (level, seed), `STAMP` every 100 ms, `UDP` (time, src, num, raw bytes), `TCP` (time, direction, source port, destination port, flags, sequence, payload bytes; `FA`/`RA` for close/refusal), `END`. P log: `SENSOR` (time, src, num, kind good/dup/bad, reason), `CONNECT`/`CONNECT_RESULT`, `SEND` (HELLO PART1/PART2/HELLO/GLUED/PING), `STOP_READ`, `RESUME_READ`, `STOP_FRAMES`, `CLOSE`, `EOF`, `STACK_ALIVE`, `RECV` (DATA src/num at read time), `RECV_LOST` (count), `STAMP`, `END`. S's own log is never judged.

## 3. Interface and requirements

| # | L | Requirement | Limit |
|---|---|---|---|
| R1 | 1 | a datagram is accepted exactly when it is 48 bytes, magic `0x5347`, version 1, source 1..4 and CRC-32 of the first 44 bytes matches; spoiled datagrams are never forwarded | exact |
| R2 | 1 | every S to client byte stream parses into whole valid frames (DATA 47 bytes, LOST 7 bytes) with no torn, merged or trailing bytes; every planned served connection gets output | exact |
| R3 | 1 | a DATA frame carries only a source in the connection's current mask, and no DATA precedes a complete HELLO; a later HELLO replaces the mask | exact |
| R4 | 1 | for an always-reading client, every good record whose first arrival is while it is subscribed is delivered once, in order per source (and in arrival order); no record arrives before subscription or twice | exact |
| R5 | 1/2 | spoiled datagrams and repeated sensor records are never forwarded as DATA; no DATA is a record whose first arrival was before subscription or a repeat | exact |
| R6 | 1/2 | a good record reaches an always-reading client at most 50 000 us after its sensor frame | 50 ms |
| R7 | 1/2 | at least ten planned connections are served a run; clients that close and reconnect get fresh masks and no stale data; sockets are closed so 6 contexts do not run out | exact, 10 |
| R8 | 2 | a slow client that stops reading for 5..12 s is not closed; after it resumes, the first DATA after the LOST is at most 64 records old, at least the newest 16 records from before resume arrive, and 500 ms after resume every delivered record is live (50 ms) | 64, 16, 500 ms, 50 ms |
| R9 | 2 | in each gap of a slow/any client stream a LOST frame stands with exactly the number missing since the frame before; received DATA + reported LOST = records sent while subscribed; LOST is positive and only where a gap is | exact |
| R10 | 2 | a slow client is kept open through its stall; a silent client whose application frames stop for 3 s is closed between 3.0 and 4.0 s after its last client frame even though its stack still answers keepalive | 3.0..4.0 s |
| R11 | 2 | at most four clients are served at once; a fifth connection is closed within 500 000 us without disturbing the four; after the silent client is closed, the next client is served | 500 ms |
| R12 | 1/2 | the run ends by itself within the cap (L1 25 s, L2 45 s) on the model's own clock; trusted lines MODEL/END/STAMP/sensor/CONNECT exist | 25 s, 45 s |
| R13 | 1/2 | the pure functions pass the host suite on their judged corners | exact |
| R14 | 1/2 | the verdict rests on the switch capture and P's log alone, never S's console | exact |
| R15 | 1/2 | the server uses Zephyr sockets (`zsock_poll`/threads, `zsock_send`, `zsock_recv`, `zsock_accept`, `zsock_close`) with non-blocking sends or threads; keepalive may exist but does not decide application silence | exact |

**Free:** event loop with `zsock_poll` or one thread per client; non-blocking sends or blocking sends with retry on errno 105; poll timeout (event-driven up to 10 ms); queue depth 16 or 64; where the partial head record is held (the model keeps one in-flight partial record plus the waiting queue; a design may keep it in the queue head without counting it against the waiting depth); LOST sent as a queued marker at the drop or accumulated and sent before the next DATA when the client can take it; how a HELLO mask change is applied; parser structure; repeat filter as a set or a bounded table (the run has < 1000 records); whether the FIFO is an array or linked list; close order on EOF.

**The statement must say** (learnt from the host model): the exact datagram fields, byte order, CRC-32 polynomial and that CRC covers the first 44 bytes; the three kinds of spoiled datagram; the frame bytes and lengths; the ports; that TCP is a byte stream so a HELLO may arrive in two segments and a PING glued to the next frame in one segment, and HELLO may be sent again with a new mask; the 4096-byte window, the partial send return and the 10.0 s blocking wait with errno 105 and the 6 client contexts; the queue bound and drop-oldest rule, that a partially sent head record still completes and its gap is reported after it, and the exact LOST definition (count since the frame before, one gap one count, consecutive LOST frames add); the slow client's 5..12 s stall and that it is not closed; the catch-up numbers 64 / newest 16 / 500 ms live; the silent rule measured on application frames (HELLO/PING), closed 3.0..4.0 s after the last frame although the stack answers keepalive; four concurrent clients, fifth closed within 500 ms without disturbing others, next served after a silent close; 50 ms latency; at least ten connections a run; run caps; the pure function corners and that the host suite judges nothing beyond them.

## 4. Stimulus

`draw(level, seed)` in [`gate.py`](gate.py) is deterministic (random.Random seeded from seed and level). Situations are built into every seed; clients and sensors act at absolute times from connect or from the plan, separated from each other by at least 50 ms or a stated window so a correct slower design never misses one (R-c, R-g).

| Guarantee | L1 | L2 |
|---|---|---|
| duration; cap | 8.4 s; 25 s | 11.3..15.997 s; 45 s |
| sensor slots / good records | 417 slots | 565..815 slots |
| connections planned / served | 16 / 16 | 13 (12 served, fifth closed) |
| masks | drawn 1..14; c1_0 mask 15 | h0 mask 15 then glued change to 3; others 1..14 |
| split HELLO / glued PING+HELLO | 4 / 1 | 4 / 1 |
| spoiled crc / version / length | 3 + drawn 2.5 % | 3 + drawn 2.5 % |
| repeats (incl. one across reconnect) | 2 + drawn + special | 2 + drawn + special |
| slow stall (stop at 2.0 s) | - | 1, 5..12 s drawn; mask 7/11/13/14 (3 sources) so the stall always exceeds window+queue 64 |
| silent stop frames (1.5 s) | - | 1 |
| fifth connection (2.1 s) | - | 1 |
| transient reconnects after silent window | - | 8 (6.0 s..10.2 s) |

**Why these situations always arise with every correct design:** the slow client stops at a fixed 2.0 s and resumes 5..12 s later, with a three-source mask at 50 records/s so at least 150 records arrive during the stall while the peer window holds at most 87 frames and the largest queue holds 64: every correct bounded design drops and must report, and a queue of 8 or an unbounded queue differs. The silent client's last PING is at 1.35 s (frames stop at 1.5 s); the next connection starts at 6.0 s, 0.5 s after the latest allowed close (5.5 s). The fifth connects at 2.1 s when h0, h1, slow and silent are all active. The reconnect repeat has its original 20 ms before a reconnect and its repeat 130..190 ms later, after the new HELLO (non-split, accepted by 50 ms after connect), so a filter reset at connect forwards it. The reconnect masks include the repeated source, and the forced bad records (slots 12, 18, 25 = 260, 380, 520 ms) are all after a mask-15 client subscribed (0.2 s) and before its mask change (0.7 s). **R-b:** a missing MODEL/END/STAMP/planned SENSOR/CONNECT/CONNECT_RESULT or a capture sensor datagram that differs from the plan is **void**; an absent DATA, LOST, close or expected client action is a **failure**. **R-d:** every mutant fails on every seed; **R-e** all rows run on seeds 1..1000 and 50001..51000. **R-g:** the only two events closer than a reaction time are a record arriving within 150 ms before a server-initiated close (silent or slow closed early); `evaluate` accepts either answer there (the record is optional, counted in `situations` as `optional near-close records`; smallest count in section 6). No other pair of planned events is closer than 50 ms.

## 5. Levels, checks and evidence

`gate.evaluate(capture, client_log, plan)` reads the switch capture, P's log and the plan only, never S's console. Checks (weight):

| Check | L | W | Req | The line that proves it | Positive condition | The cheapest fake | The row that shows it fails |
|---|---|---:|---|---|---|---|---|
| `framing` | 1/2 | 3 | R2 | reassembled S->client TCP stream parsed into whole frames, no trailing bytes, no server task error; a served connection has frames | every connection; every frame 47 or 7 bytes | send raw record bytes, a torn short send, a wrong length field | `data_includes_crc`, `length_little_endian`, `send_short_as_all`, `silent` |
| `selection` | 1/2 | 3 | R3 | DATA source against the mask of the latest complete HELLO; no DATA before HELLO; no DATA at all if none | every DATA frame | ignore mask, invert mask, send before HELLO | `mask_ignored`, `mask_inverted`, `lost_for_everything` |
| `complete` | 1/2 | 3 | R4 | DATA keys against good records first seen while subscribed; once, rising per source, all for always-reading clients | every served connection | replay last record, drop a source, duplicate | `data_from_last`, `replay_same_plan`, `no_dup_filter`, `socket_not_closed_on_eof` |
| `bad-records` | 1/2 | 2 | R5 | DATA body equals a good record's first 44 bytes and its key is in the subscribed set, once per connection | every DATA frame | forward CRC-bad, version-bad or length-bad datagram; forward a repeat; forward a duplicate across reconnect | `bad_crc_ignored`, `bad_version_ignored`, `bad_length_ignored`, `dup_filter_reset_reconnect` |
| `latency` | 1/2 | 3 | R6 | P `RECV` time minus the sensor `UDP` capture time of that record | every DATA read by an always-reading client (L1 all; L2 healthy and transient) | block the loop on the slow client; answer only one client | `blocking_send_one_loop`, `answer_one_client_only`, `answer_slow_only` |
| `reconnect` | 1/2 | 2 | R7 | `CONNECT_RESULT`, DATA per planned served connection, count >= 10; no DATA after client FIN | every planned served connection | leak the socket of a dead client, never serve after reconnect, keep stale socket | `socket_not_closed_on_eof`, `parser_one_frame_per_recv`, `silent` |
| `loss-report` | 2 | 3 | R9 | LOST counts placed between DATA frames against records first seen while subscribed; received + reported = sent | every gap of every connection | never send LOST, wrong count, LOST before/after the wrong records, count unsubscribed records | `lost_never_sent`, `lost_count_wrong`, `lost_before_older`, `mask_after_count` |
| `catch-up` | 2 | 3 | R8 | first DATA after LOST age in records, newest 16 before resume present, live latency 500 ms after resume, slow not closed | the slow client's stall | tiny queue, unbounded queue, drop newest, close slow | `queue_unbounded`, `close_slow_client` |
| `silent` | 2 | 3 | R10 | capture client frames on the silent port; server FIN/RST time minus last frame time | 3 000 000 <= diff <= 4 000 000 us | judge by keepalive (never closes), never close, close at 1 s | `silent_by_keepalive`, `silent_too_early`, `silent` |
| `full` | 2 | 3 | R11 | fifth port server FIN/RST minus connect time; existing clients not closed within 500 ms; a transient after the silent window receives DATA | fifth <= 500 ms, none disturbed, next served | serve the fifth, close an existing client, never free the silent slot | `serve_fifth`, `silent_by_keepalive`, `answer_slow_only` |
| `run-completes` | 1/2 | 1 | R12 | MODEL/END/STAMP lines and end time <= cap | every run | none (the model's lines) | `silent` (only completion passes) |

Level 1 has 6 run checks (16 points) plus `run-completes` (1) and the three contract checks build/host-tests/trusted-inputs add 1 each: 20. Level 2 has 10 run checks (28) plus `run-completes` (1) and the three contract checks: 32. **Reading order:** build, host-tests, trusted-inputs, run-completes, framing, selection, complete, bad-records, latency, reconnect, loss-report, catch-up, silent, full.

**Completion and the processor budget.** `labkit.completion`'s stamped line is `<t_us> STAMP` every 100 ms. Step 1 measures the cost of 30 virtual s on two F746 boards: 42.4, 45.6, 49.1 processor s with 1, 2, 3 clients (measured, `stream-probe/README.md:18`); step 4 sets the budget at three times the dearest accepted design (level 1 and level 2) and flies never-sleeping rows. Set in step 4: level 1 cap 25 s virtual and level 2 cap 45 s virtual, both well above the reference's 8.4 s and 11.3..15.997 s; a check that found none of its situations fails and says what was missing.

## 6. Mutants and accepted alternatives (predictions before any mutant runs in Renode)

Each row is the reference with one change. **always** fails on every seed of both bases; **sometimes** fails on a part of them; every other check passes. `test_gate.py` holds each row to these two sets on seeds 1..20; the full 1000-seed shares are printed by `gate.py`. Build, trusted-inputs and host-tests are left out.

**Level 1 (13 mutants)**

| Row | The change | always | sometimes |
|---|---|---|---|
| `no_dup_filter` | repeats are forwarded | bad-records, complete, latency | |
| `dup_filter_one_deep` | filter remembers only the previous record | bad-records, complete, latency | |
| `dup_filter_reset_reconnect` | filter is reset when a client connects | bad-records, complete, latency | |
| `dup_filter_by_number` | filter keys on number only (sources collide) | complete | framing, reconnect |
| `parser_one_frame_per_recv` | client parser assumes one frame per recv (split HELLO lost, glued HELLO dropped) | complete, framing, reconnect | |
| `mask_ignored` | forwards every source regardless of HELLO mask | bad-records, complete, selection | |
| `mask_inverted` | applies the complement of the mask | bad-records, complete, selection | framing, reconnect |
| `bad_crc_ignored` | accepts a datagram with bad CRC | bad-records, complete | |
| `bad_version_ignored` | accepts version 2 | bad-records, complete | |
| `bad_length_ignored` | accepts length 47 or 49 | bad-records, complete | |
| `data_includes_crc` | DATA body includes the 4 CRC bytes (51-byte frame) | bad-records, complete, framing, latency, reconnect, selection | |
| `length_little_endian` | writes the frame length little-endian | bad-records, complete, framing, latency, reconnect, selection | |
| `socket_not_closed_on_eof` | forgets the slot on EOF but never calls `zsock_close`; contexts run out after 6 | complete, framing, reconnect | |

**Level 2 (15 mutants)**

| Row | The change | always | sometimes |
|---|---|---|---|
| `send_short_as_all` | takes a short non-blocking send (7 of 47) as the whole frame | bad-records, catch-up, complete, framing, loss-report | |
| `blocking_send_one_loop` | one loop, blocking send to each client in turn (W-block); blocks 10 s on the slow client | catch-up, complete, framing, full, latency, loss-report, reconnect, silent | |
| `partial_record_dropped` | when the queue is full, drops the partly sent head record from the queue | bad-records, catch-up, complete, framing, loss-report | |
| `lost_before_older` | keeps older waiting records, drops the newcomer, and puts the LOST frame before the older records | catch-up, loss-report | |
| `lost_count_wrong` | counts every drop as two | loss-report | |
| `lost_never_sent` | drops silently, never sends LOST | catch-up, complete, loss-report | |
| `queue_unbounded` | queue never bounded, no drops, no LOST | catch-up | |
| `close_slow_client` | closes a client as soon as its queue drops | catch-up, complete, framing, loss-report | |
| `silent_by_keepalive` | judges silence by TCP keepalive (stack answers, so never closes) | complete, framing, full, reconnect, silent | |
| `silent_too_early` | closes after 1.0 s without a client frame | full, silent | |
| `socket_not_closed_on_eof` | leaks the socket of a dead client; contexts run out | complete, framing, reconnect | |
| `serve_fifth` | allows five clients | full | |
| `mask_after_count` | counts an unsubscribed record as dropped when the queue is full | loss-report | |
| `dup_filter_reset_reconnect` | filter reset at connect | bad-records, complete, latency, loss-report | catch-up |
| `parser_one_frame_per_recv` | one frame per recv | complete, framing, loss-report, reconnect | |
| `lost_for_everything` (red team) | reports LOST for every record and sends no DATA | bad-records, catch-up, complete, full, latency, reconnect, selection | loss-report |
| `data_from_last` (red team) | sends the previous record again instead of the new one | catch-up, complete, latency, loss-report | selection |
| `answer_slow_only` (red team) | answers only the slow client (third connection) | complete, framing, full, latency, loss-report, reconnect | |
| `replay_same_plan` (red team) | sends a fixed record (1/1) instead of the sensor input | bad-records, catch-up, complete, latency, loss-report, selection | |
| `lost_for_everything` (L1 red team) | reports LOST for every record (no DATA) | bad-records, complete, latency, reconnect, selection | |
| `data_from_last` (L1 red team) | repeats the previous record | complete, latency | selection |
| `answer_one_client_only` (L1 red team) | answers only one of the two clients | complete, framing, reconnect | |
| `replay_same_plan` (L1 red team) | sends a fixed record | bad-records, complete, latency, selection | |

**Silent firmware (`silent`):** every check but `run-completes` fails, on every seed of both bases (L1: bad-records, complete, framing, latency, reconnect, selection; L2: the same plus catch-up, full, loss-report, silent).

**Accepted alternatives** (pass every check on 1000 of 1000 seeds of both bases)

| Alternative | Differs from the reference in | L |
|---|---|---|
| `reference` | one loop `poll` (50 ms timeout), non-blocking sockets, depth 16, drop oldest, LOST marker queued at the drop | 1, 2 |
| `queue64` | waiting queue depth 64 instead of 16 | 1, 2 |
| `poll10ms` | the loop looks every 10 ms instead of waking on socket events / 50 ms | 1, 2 |
| `lost_on_take` | drops the oldest waiting record, keeps a pending loss count and sends LOST only when the client can take it (before the next DATA) | 1, 2 |
| `thread_block` | one thread per client with blocking sends and a queue each; on errno 105 ENOBUFS after 10.0 s it retries the same remaining bytes without closing (stops of 5..12 s: the first blocking wait may return 105 at 10 s, the retry completes when the client reads again; statement allows it) | 1, 2 |

**Range ends and two ends together:** queue depth 16 or 64 × lost marker at drop or only on take × loop event/50 ms or 10 ms (8 designs) pass on seeds 1..10 of both levels (`test_range_ends_and_two_ends_together_pass`); the reference and its four alternatives pass on seeds 1..20 in the tests and 1000/1000 seeds of both bases in the study. **Designs that fail, and should:** `queue_unbounded` (catch-up), `lost_count_wrong` and `mask_after_count` (loss-report), `serve_fifth` (full), `silent_too_early` (silent), `blocking_send_one_loop` (latency and its collateral row), each on every seed.

**Situations, smallest count in a run over 1000 seeds, reference and every alternative:**

| Situation | L1 smallest | L2 smallest |
|---|---:|---:|
| split HELLO | 4 | 4 |
| glued PING+HELLO | 2 | 1 |
| spoiled crc / version / length | 1 / 1 / 1 | 1 / 1 / 1 |
| repeat record | 6 | 10 |
| mask change | 2 | 1 |
| slow stall / slow LOST frames | - / - | 1 / 1 |
| silent stop | - | 1 |
| fifth connection | - | 1 |
| connections served | 16 | 13 |
| optional near-close records (R-g) | 0 | 11 |

**R-g's count:** 11 optional near-close records in the smallest L2 run (inside 150 ms before a server-initiated close), 0 in L1; every other timed situation has a single right answer. The forced spoiled records give at least one of each kind per seed (drawn spoiled slots add about 2.5 % more).

## 7. Interface the student must not change

Harness-owned, replaced before the build: P's trusted firmware, the Renode topology and switch capture script, the plan writer, `scenario.yaml`, the harness and `labkit`. Student: the firmware source (pure codec/filter/queue and server loop) and its build file. The pure API (given in the statement, with the host suite's judged corners):

```c
/* sg.h: given */
#define SG_RECORD_LEN 48
#define SG_DATA_LEN 44
#define SG_MAGIC 0x5347
#define SG_VERSION 1
#define SG_PORT_UDP 5000
#define SG_PORT_TCP 502
#define SG_MAX_CLIENTS 4
#define SG_QUEUE_DEPTH 16        /* 16 or 64 accepted */
#define SG_RECV_WINDOW 4096
#define SG_BLOCK_SEND_US 10000000
#define SG_LATENCY_US 50000
#define SG_SILENT_MIN_US 3000000
#define SG_SILENT_MAX_US 4000000
#define SG_CATCHUP_AGE 64
#define SG_CATCHUP_NEWEST 16
#define SG_CATCHUP_LIVE_US 500000
enum { SG_DATA = 1, SG_LOST = 2, SG_HELLO = 16, SG_PING = 17 };
#define SG_MSG_DONTWAIT 0x40

/* yours, pure, in the host suite */
uint32_t sg_crc32_ieee(const uint8_t *data, size_t len);
bool     sg_check_datagram(const uint8_t *raw, size_t len, struct sg_record *out, int *why);
struct sg_parser { uint8_t buf[SG_RECORD_LEN * 2]; size_t n; };
int      sg_parser_feed(struct sg_parser *p, const uint8_t *data, size_t len,
                        struct sg_frame *out, size_t max_out);
struct sg_filter { /* yours, bounded */ };
bool     sg_filter_seen(struct sg_filter *f, uint8_t source, uint32_t number);
struct sg_queue { /* yours, bounded, drops oldest */ };
bool     sg_queue_push(struct sg_queue *q, const struct sg_record *r, bool *dropped);
bool     sg_queue_pop(struct sg_queue *q, struct sg_record *r);

/* yours, server side */
int  sg_start(void);                 /* sockets, non-blocking or threads, return ready */
void sg_loop_or_threads(void);       /* serves clients until reset */
```

**Known answers of the host suite** (worked in `test_gate.py`): `crc32_ieee("123456789") = 0xcbf43926`; a 48-byte record with magic `0x5347`, version 1, source 2, number 7, time 123456 and samples 0..31 checks good; flipping byte 20 is `crc`, version byte 2 with recomputed CRC is `version`, 47 or 49 bytes is `length`, source 5 with recomputed CRC is `source`; `data_frame` is 47 bytes, `lost_frame(5)` is 7 bytes (`00 05 02 00 00 00 05`), `hello_frame(0x0a)` 4 bytes, `ping_frame()` 3 bytes; feeding the four frames 1 byte at a time or in 2, 3, 7, 100 byte chunks gives the same frames and no leftover; `RepeatFilter` rejects a repeated `(source, number)` and accepts a new source with the same number; `RecordQueue(4)` pushing 0..5 drops 0 then 1 and counts 2, leaving [2,3,4,5].

**The corners of the pure functions** (the statement says each and the suite judges nothing beyond them):

| Function | Judged | Not judged |
|---|---|---|
| `sg_crc32_ieee` | standard IEEE vector `"123456789"` and any byte string used by a record | streaming CRC state |
| `sg_check_datagram` | `len` 0..64; good 48 bytes; CRC, version (2), length (47/49), source (0, 5), magic wrong | `time` wrap, sample content |
| `sg_parser_feed` | any split of the 4 valid client frames (HELLO/PING) and 2 server frames (DATA/LOST) into chunks 1..n; several frames in one chunk; trailing partial kept | malformed frame recovery beyond rejecting `len < 1` |
| `sg_filter_seen` | first `(source, number)` true, same again false, different source with same number true, reset clears | memory bound for a million records |
| `sg_queue_push/pop` | depth 1..64; push beyond depth drops the oldest, increments count and returns it; pop order | concurrent access (one thread owns the queue or locks) |

## 8. Cost and build order

| Measure | Value | From |
|---|---|---|
| Host study | 1000 seeds, both levels, all rows | `gate.py --runs 1000 --jobs 2`: wall 1061 s (seeds 1..1000); `--first 50001 --jobs 2`: wall 1068 s CLI (script wall 1067 s, seeds 50001..51000) |
| Wall per level, 1000 seeds | L1 ~284 s, L2 ~777 s (base 1; level 2 workers started at elapsed 4:44) | `gate.py` process observation and 1061 s total |
| Log lines, reference | capture 997 (L1) / 1906 (L2) entries; P log 999 / 1911 entries | host model, seed 1 |
| Virtual time | L1 8.4 s; L2 11.3..15.997 s, reference seeds 1..1000 (cap 25 / 45 s) | host model |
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

**Given by the statement:** 48-byte datagram layout, magic, version, CRC-32 IEEE, ports, 50 records/s, repeat up to 200 ms, three spoiled kinds; frame lengths and types, HELLO mask, PING 500 ms, split 100..300 ms; 4096 window, 10 s blocking wait errno 105, 6 client contexts; 4 concurrent clients, fifth closed 500 ms; 50 ms latency; slow 5..12 s not closed; catch-up 64 / newest 16 / 500 ms live; silent close 3.0..4.0 s on application frames; at least 10 connections; run caps 25/45 s; 16/64 queues; drop oldest; LOST exact count.

**Assumed, step 1 measures:** the one-way delay 300 us (inside the measured 200..500 us range); the exact sensor/client plan times (2.0 s slow stop, 1.5 s silent stop, 2.1 s fifth, 6.0 s transients) and that a design reacts within 50 ms so situations are never missed; the 300 ms optional near-close window; the cost and wall/memory of a 18 s run with P and S; the capture size and log volume; that P's bigger RX pool (256/512 buffers, window capped 4096) is enough for a slow client and four clients (probe used it for three). **What the twin cannot show:** real PHY/link negotiation, cable or switch latency, TCP congestion control beyond the fixed 4096 window, retransmission timing and loss on a real link, burst loss above 4 datagrams (probe Q6), a connection dropped by a real network reset (probe Q7), IPv6, memory exhaustion of Zephyr's heap beyond the 8 contexts, and a client that stops reading for longer than 12 s.

**The first risk is a question:** *when board S runs the reference server under four clients (one stalled 12 s, one application-silent, a fifth refused) and four sensors at 50 datagrams/s, what are the worst latency from the sensor's frame to the fast client's read, the number of lost/short sends, the 30 s processor cost and the peak memory, and is P's receive pool still enough to keep the fast client live?* If the latency exceeds 50 ms after transport and scheduling on the twin, or S's stack needs more than 6 client contexts or more buffers than the base configuration grows, the latency limit or the context rule must change before step 2. A second question: does the switch capture preserve the exact byte and time of every partial send so `evaluate` can judge framing and LOST gaps on the twin as it does on the host model?

## Margins

Limits from the statement, reference worst over seeds 1..1000 and 50001..51000 of both levels; margin is `(limit - worst) / limit` for a max and `(worst - limit) / limit` for a min. The complete numbers are printed by `gate.py --runs 1000`; the table below is filled from the study.

| Quantity | Limit | Reference worst | Margin | Accepted design nearest to it | Its margin | Nearest natural design outside |
|---|---:|---:|---:|---|---:|---|
| latency sensor to client | 50 000 us | 600 us | 98.8 % | all alternatives 600 us | 98.8 % | `blocking_send_one_loop` > 50 ms (10 s) |
| catch-up first DATA after LOST age | 64 records | 15 | 76.6 % | `queue64` 63 | 1.6 % | `queue_unbounded` no LOST (backlog > 64 records) |
| catch-up newest 16 / live latency | 16 present; 50 000 us | 16 present; 600 us | exact; 98.8 % | `queue64` 16 present | exact | `queue_unbounded` no LOST |
| silent close after last frame | 3.0..4.0 s | 3.5097 s | 17.0 % / 12.3 % | all alternatives 3.5097 s | same | `silent_too_early` 1.0 s; `silent_by_keepalive` never |
| fifth client closed | 500 000 us | 0 us | 100 % | all alternatives 0 us | 100 % | `serve_fifth` never closed |
| run virtual time L1 / L2 | 25 s / 45 s | 8.4 s / 15.997 s | 66.4 % / 64.5 % | same | same | none in the model (a design that never ends would fail `run-completes`) |
| connections served | 10 | 16 (L1) / 13 (L2) | exact count | same | same | `socket_not_closed_on_eof` 6 |
| records lost/reported for a healthy client | 0 | 0 | exact | 0 | exact | `lost_never_sent`, `lost_count_wrong` |

The silent window 3.0..4.0 s cannot hold 25 % of both bounds at once: the best point is 3.4286 s with 14.3 % of both bounds; the reference closes at 3.5 s + up to 50 ms poll timeout (3.51 s), leaving 17.0 % of the lower bound and 12.3 % of the upper; the window width is 1 s and the design is 0.51 s from its centre (51 %). The `queue64` range-end design sits at 63 of 64 records (1.6 %) because the statement promises 64; the reference sits at 15 (76.6 %).

## Decisions bent

1. **D1, capture as structured records.** In `gate.py` capture and P log are lists of structured tuples rather than text lines, to keep the 1000-seed study inside its wall limit; the fields and times are those of the future twin's `<t_us> KIND ...` lines and `evaluate` reads only those two streams and the plan. The twin writes lines.
2. **D3, HELLO may repeat.** The protocol says a client sends HELLO with a mask; to exercise "some PINGs glued to the next frame" without two connections, a HELLO may be sent again on the same connection and replaces the mask. The statement says so; `selection` and `complete` follow the latest complete HELLO.
3. **D4, order across sources.** The model requires DATA in arrival order across sources (which implies order per source), because LOST counts records across all subscribed sources since the frame before; the statement asks for arrival order.
4. **D5a, the queue and the partial head.** The measured probe code keeps a partially sent head and drops the newcomer, which makes the queue hold the *oldest* records and fails "at least the newest 16 arrive" every seed. The reference and accepted designs keep the partial head **in flight** (it is not counted against the waiting depth, or the oldest **waiting** record behind it is dropped) and drop the oldest waiting record, so the newest 16 (or 64) arrive after the LOST and the first DATA after LOST is 15 (or 63) records old. The statement says this; the model's `lost_before_older` row and the removed `queue_drop_newest` candidate are the natural wrong choices.
5. **D5b, slow mask and stall volume.** The slow client's mask is drawn from the three-source masks 7/11/13/14 and its stall is 5..12 s, so at least about 150 records arrive during the stall while window+queue64 is 151 at most; without this a short stall with a one-source mask fits in window+64 and an unbounded queue would be indistinguishable from a bounded one.
6. **D5c/D7, blocking send and 5..12 s stops.** A blocking send returns part, then waits 10.0 s and returns -1 errno 105. A thread-per-client design with blocking sends is accepted if it treats errno 105 as a retry of the same remaining bytes and does not close the slow client (`thread_block` accepted); the statement allows this and does not forbid blocking sends; the one-loop blocking design fails latency (`blocking_send_one_loop`) by 10 s against 50 ms. A design that closes on errno 105 fails catch-up in 8 of 12 s stalls.
7. **D5d, four clients against 6 contexts.** The stack has 6 client contexts measured; the statement limits the application to four concurrent clients and requires the fifth connection closed within 500 ms. A design that allows 5 (`serve_fifth`) is caught by `full`; the model still serves six in the raw socket calibration (six contexts available, seventh refused), so the pool rule is tested separately from the application limit.
8. **R-g, near-close records.** A record arriving within 150 ms before a server-initiated close (silent timeout, or an early close of the slow client) may or may not be delivered by a correct design; `evaluate` excludes those keys from the required set and accepts them if present. 14 such records per L2 seed; no other ambiguous pair.
9. **D6, red team rows.** The cheap fakes are rows: `lost_for_everything`, `data_from_last`, `answer_slow_only`/`answer_one_client_only`, `replay_same_plan`, plus the mutant `lost_never_sent`; each fails its check set on every seed of both bases.
10. **D8, mutant count.** Level 1 has 13 mutants and level 2 has 15, plus 4 red-team rows a level and the silent firmware. Five level-2 candidates used in development (`queue_drop_newest`, `queue_depth_8`, `silent_never`, `no_dup_filter`, `mask_ignored`) were cut from the pack to keep the 1000-seed study within the 30-minute limit; `queue_unbounded` is the remaining catch-up queue mutant (it keeps every record, sends no LOST, and fails catch-up). The pack's 15 mutants are those in the section 6 table.
