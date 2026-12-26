# Journal of Sofia Martins

## Block 1, start (min 0)

Reading `problem/problem.md` closely. This is a Modbus TCP ↔ RTU gateway. I have not seen Modbus before, so I am taking the definitions from the statement and the glossary only.

Terms I looked for and what I found:
- **MBAP** (Modbus Application Protocol header, 7 bytes): defined in section 2. `tid` (2 bytes), `proto` (2 bytes, 0), `length` (2 bytes, counts unit id + PDU), `unit` (1 byte), then PDU. Big-endian.
- **PDU**: function code + data, 1..253 bytes, after the MBAP header (TCP) or after the unit id (RTU). Defined in glossary.
- **RTU frame**: unit id, PDU, CRC-16/MODBUS two bytes **low byte first**. Example: `01 03 00 00 00 01 84 0A`.
- **CRC-16/MODBUS**: start `0xFFFF`, shifted through reflected polynomial `0xA001`. The statement gives the bits-and-shifts recipe but not a worked derivation; I write the algorithm in my notes below. Check value: `"123456789"` → `0x4B37`, and `010300000001` → `84 0A` (low byte 84, high 0A), `010302002a` → `39 9B`.
- **T3.5 = 1750 µs** silence ends a frame; **T1.5 = 860 µs** maximum pause inside a frame. A good reply can arrive in 2–3 parts with pauses 300–600 µs, so it is still one frame. A pause ≥ T3.5 before a byte starts a new frame.
- **exception PDU**: function with bit `0x80` set, then one code byte. Device exceptions (`0x01`, `0x02`, `0x04`) are forwarded unchanged. Gateway-generated timeout/broken-reply code is `0x0B`. `0x04` is *not* the timeout code.
- **ADU**: the statement uses "ADU" for a whole Modbus TCP message (header + PDU) but never spells out the abbreviation. I assume "Application Data Unit" and treat it as the whole byte string on one connection.
- Other unexplained abbreviations: **RS-485** (the serial bus), **SCADA** (the dispatcher's client), **MB-AP / MB-SL / MB-TCP** (reference document names), **Erasmus** (not technical).

Equations written down before coding:
```
crc = 0xFFFF
for each byte b:
    crc = crc XOR b
    repeat 8 times:
        if (crc AND 1): crc = (crc >> 1) XOR 0xA001
        else:           crc = (crc >> 1)
```
Frame check: a reply frame `f[0..n)` is good iff `n >= 4`, the low-first CRC of `f[0..n-2)` equals `(f[n-2] | f[n-1]<<8)`, `f[0] == unit`, and `f[1] == function` or `f[1] == (function | 0x80)`. PDU length = `n - 3`.
Time check: frame is done when `len > 0` and `(now - last_us) >= 1750` (unsigned subtraction so wrap-around still works, if my C is right; I will test the normal case).

Ambiguities I noticed for later:
- `mbap_parse` must be negative for a length of 0, 1 or above 254; so valid length is 2..254 (PDU 1..253 + unit). "returns 0 when more bytes are needed" — does that include `n < 6`, where even the length field is not complete? I think yes: with 5 bytes we cannot know the length, so return 0. I will check the sample test says `mbap_parse(req_adu, 5, &h) == 0`.
- `answer_exception` starter sends 9 bytes (header length 3: unit + function|0x80 + code). That matches an exception PDU of 2 bytes.
- The report says 78 host cases include `rtu_rx` cases; my struct layout must make an all-zero struct empty. I will use `len == 0` as empty, and `last_us == 0` is harmless because a frame with `len == 0` is never done.

Plan for this block: do TODO 1 and TODO 2 in `mbap.c` first (the statement's TODO table starts there), check my equations by hand against the examples, and start on the pure functions; leave the Zephyr gateway loop for later blocks.

Starting to edit `firmware/src/mbap.c`.

## Block 1, edit ~min 20–27
Doing: wrote `mbap_parse` (TODO 1) and `mbap_build` (TODO 2) in `mbap.c`, following the MBAP table and the glossary sentence exactly. For `mbap_parse` I return 0 until 6 bytes are present; then I read `tid`, `proto`, `length` big-endian and reject `length < 2 || length > 254` with -1; then wait until `n >= 6 + length`, fill `unit`, return `6 + length`. I also filled `rtu_rx.h` with `frame[260]`, `len`, `last_us` (zero means `len == 0`, so an all-zero struct is empty) and implemented `crc16_modbus` in `rtu.c` from the shift-and-XOR equation I wrote above.
Check by hand: for `"123456789"` I trust the sample's `0x4B37` to confirm the bit order when I run the host tests; `mbap_build` writes `out[4..5] = n + 1` big-endian so the length counts unit + PDU (for a 4-byte PDU it writes 5, matching the sample `00 05`).
Typing: 40 typed lines this block, slightly over the 30-line pace (26.7 min charged), so I stop here rather than rush the rest.
Expect next block: finish `rtu_build`, `rtu_rx_byte`, `rtu_rx_done`, `rtu_check`, then run `check` to see the sample tests. I am not sure yet about the exact minimum length in `rtu_check`; I plan `n >= 5` so the PDU is at least 2 bytes (function + one byte), and an exception must be exactly 2 PDU bytes.
Feeling: confidence 3/5 on the pure functions, frustration 1/5. The statement is precise but dense; the abbreviation "ADU" still bothers me because it is never written out.
Next: finish `rtu.c` TODO 4–7.

BLOCK DONE

## Block 2, edit ~min 27–48
Doing: finished the pure functions in `rtu.c`: `rtu_build` puts unit, PDU, then CRC low byte then high byte (from my equation `crc & 0xFF`, `crc >> 8`); `rtu_rx_byte` resets `len` when the unsigned gap `t_us - last_us >= 1750`, appends the byte and updates `last_us`; `rtu_rx_done` returns `len > 0 && now_us - last_us >= 1750`; `rtu_check` requires `n` in 5..256, checks CRC low-high on `f[0..n-2)`, `f[0] == unit`, `f[1] == function` (PDU length `n - 3`) or `f[1] == function | 0x80` (must be exactly 2 PDU bytes), else negative.
Result: ran `check` (first use). All 11 sample tests PASS, including `crc-123456789`, `mbap-build`, `rtu-build`, `rtu-check-good`, `rtu-check-bad-crc`, `rx-paused`. Exit code 0.
Typing: 32 typed lines this block, 21.3 minutes charged.
Feeling: confidence 4/5, relieved. I was unsure about requiring `n >= 5` and about the unsigned time subtraction, but the sample tests including the 500 µs pause passed. I still do not know the grader's 78 cases, only the samples.
Next block: `gateway.c`. I wrote the plan in my head: `transact` sleeps 2.5 ms so the bus is silent, flushes stale bytes, sends unit+PDU+CRC, reads bytes with `rs485_get` into a zeroed `struct rtu_rx` until `rtu_rx_done` or 300 ms after the send, then calls `rtu_check(f, len, unit, pdu[0])`; on a positive length copy `f+1` (the PDU) to `reply`. One transaction at a time. For the two clients I plan `zsock_poll` on the listening socket and both client fds, a per-client receive buffer, `mbap_parse` to find whole ADUs, `mbap_build` to answer, and `0x0B` with the request's `tid`/`unit`/function when `transact` fails. I will do `transact` first.

BLOCK DONE

## Block 3, edit ~min 48–77
Doing: implemented `transact` (TODO 9) in `gateway.c`, plus a small `now_us()` helper using `k_cyc_to_us_floor64(k_cycle_get_64())` as `gw_bus.h` says. Steps: build the RTU frame with `rtu_build(frame, unit, pdu, n)`, `k_usleep(2500)` for the silence before the request, `rs485_flush()` for stale bytes, `rs485_send(frame, flen)`, deadline `now_us() + 300000`. Zero a `struct rtu_rx`. Loop: if the receiver has bytes, stop when `rtu_rx_done`; otherwise wait with `rs485_get(..., K_USEC(rx.last_us + 1750 - now))` and feed any byte to `rtu_rx_byte`. If no bytes yet, stop at the 300 ms deadline, else wait with `rs485_get(..., K_USEC(deadline - now))`. When the frame is done, `rtu_check(rx.frame, rx.len, unit, pdu[0])`; if positive, `memcpy(reply, rx.frame + 1, plen)` (frame byte 0 is unit, so PDU starts at 1) and return `plen`; otherwise -1. A device exception also passes `rtu_check` with length 2, so `gateway_run` can forward it unchanged by using this positive return, and call `answer_exception(..., 0x0B)` only when `transact` returns negative.
Also looked at TODO 10 `answer_exception`: the starter's 9-byte array already copies tid, writes proto 0, length 3 (unit + 2-byte exception PDU), unit, `function | 0x80`, code. I left it unchanged because its header arithmetic matches `mbap_build` for a 2-byte PDU.
Typing: 44 lines, 29.3 minutes charged this block.
Feeling: confidence 3/5. I am worried whether `rx.len > 0` branch could loop without waiting if `rtu_rx_done` is false and `wait` is tiny, and whether `k_usleep` inside the gateway task yields properly; I will see in the first twin run. Also I have not verified `gateway.c` compiles for Zephyr yet, only `mbap.c`/`rtu.c` through `check`.
Next: `gateway_run` (TODO 11): two clients with poll, per-client buffers, parse whole ADUs with `mbap_parse`, one `transact` at a time, reply with `mbap_build` or exception 0x0B.

BLOCK DONE

## Block 4, edit ~min 77–114
Doing: wrote the TODO 11 helpers in `gateway.c`: `struct client { int fd; uint8_t buf[1032]; size_t len; }`, `send_all` (loops `zsock_send` until all bytes sent or error), `close_client`, and `serve_buffered` which walks a client's buffer with `mbap_parse`: `al == 0` breaks (wait for more TCP segments), `al < 0` closes, otherwise `transact(h.unit, pdu, h.length - 1, rep)`; if return > 0 sends `mbap_build(out, &h, rep, rl)`, else `answer_exception(..., pdu[0], 0x0B)`; shifts the consumed bytes with `memmove`.
Then I wrote the new `gateway_run` with `zsock_poll` on the server and two clients, but after that `typing-left` said 95 typed lines of the 60-line allowance, 35 over. I did not want to lose the block, so I reverted `gateway_run` to the starter loop (it compiles on its own; the helpers are unused for now) and checked `typing-left`: 56 typed lines, 37.3 minutes charged. The poll loop will go in the next block.
Feeling: confidence 3/5, a bit frustrated with the typing allowance — I wrote the whole loop in one go and had to take it out. Lesson: write in smaller edits and check `typing-left` before adding the rest.
Next block: paste the two-client `zsock_poll` loop into `gateway_run` and then run the twin for the first time.

BLOCK DONE

## Block 5, edit + first twin run (~min 115)
Doing: replaced the starter loop in `gateway_run` with the `zsock_poll` loop over the listening socket and the two client slots: accept if the server is readable (put the fd in the first free slot, else close); for each client slot with an event, `zsock_recv` into `cl[i].buf + cl[i].len`, close on `r <= 0` (the other client is unaffected), otherwise add `r` to `len` and call `serve_buffered`. `typing-left` says 39 lines, 26 minutes this block.
Expect: the build succeeds; the host suite should stay green (pure functions unchanged). The run should at least connect both clients and put requests on the bus. I am not sure whether the gateway task's timing or the `zsock_poll` call signature will compile on Zephyr.
Running the twin now.

## Block 5, after the first twin run (min ~141)
Result: the first full run PASSED everything: build OK, 78/78 host cases, trusted files unchanged, simulation reached 32.5 s, and all 12 checks green (two-clients, mbap, rtu-request, bus-timing, replies, no-answer, broken-reply, own-answer). Final line: `31/31 points; task progress 10/10 checks beyond the starter`.
Feeling: confidence 5/5, very relieved and a little surprised it passed on the first run after all the careful timing arithmetic. The typing allowance frustrated me more than the protocol; I lost time in block 4 because I wrote the whole poll loop at once and had to revert it.
What helped: writing the CRC equation and the T3.5 check on paper before typing; testing the pure functions with `check` before touching Zephyr; keeping the request parser per client with `mbap_parse` returning 0 for partial ADUs.
What was unclear in the statement: the abbreviation **ADU** is used repeatedly and never expanded (I assumed "Application Data Unit"); **RS-485**, **SCADA**, **MB-AP**, **MB-SL**, **MB-TCP** are not explained; the phrase "the character time of the 19200 8E1 line is not modelled" was confusing at first; "flaky unit" is only explained later through the request kinds table. Also the first block start said the pace was 30 lines and hard allowance 60, but it was not obvious that going over the pace would charge extra minutes (my 40-line block cost 26.7 minutes); the `typing-left` output explains it only after you exceed the pace.
Session done: passed with 1 twin run, 1 `check`, 0 hints, about 141 minutes.

BLOCK DONE