# MeterLink, level 2: the window

A three-phase meter's service port lets a reader read registers by number. The reader announces frame size and how many frames may be on the way, and sometimes says "not ready". Frames get lost and the inspector may leave without saying goodbye. Write the meter's firmware at level 2, "the window": long answers, the maximum and window, not ready, retransmission, repeated requests and the time-out, from the level 1 solution. This statement is the standard: the rules follow High-Level Data Link Control (HDLC) in style, and the lab claims no conformance. What this statement does not say is not graded.

## What you get

| File | Whose |
|---|---|
| `firmware/src/ml_frame.c` | **yours**: `ml_fcs`, `ml_build`, `ml_rx_byte`, `ml_may_send`, `ml_acked` |
| `firmware/src/meterlink.c` | **yours**: `ml_run` |
| `firmware/include/meterlink.h` | given: constants, structs, declarations |
| `firmware/src/main.c`, `firmware/src/ml_io.c` | given: thread, receive interrupt, UART, registers |
| `firmware/prj.conf`, `firmware/boards/stm32f4_disco.overlay`, `firmware/CMakeLists.txt` | given: build setup |
| `firmware/tests/` | given: host suite and shim |
| `renode/README.md` | given: emulated hardware, log |

The grader replaces the given files with its own copy; write only `src/ml_frame.c` and `src/meterlink.c`. The level 2 starter is a working level 1 solution with `TODO(level 2)` marks.

Functions in `meterlink.h` you call:

| Function | What it does |
|---|---|
| `ml_byte_get(b, wait_us)` | waits up to `wait_us` microseconds for a byte; 0 polls |
| `ml_send(p, n)` | sends `n` bytes and returns when handed over |
| `ml_now_us()` | current simulated time in microseconds |
| `ml_address()` | the meter's own address byte |
| `ml_reg_read(reg, out, max)` | reads register `reg` now into `out`; returns length |

Functions you write in `src/ml_frame.c`, tested on the host:

| Function | What it returns |
|---|---|
| `ml_fcs(p, n)` | the check over `n` bytes |
| `ml_build(out, ...)` | writes the whole frame, both flags included, into `out`; returns its length |
| `ml_rx_byte(rx, byte, out)` | takes the next byte; true when it completes a good frame, whatever its address, then in `out`: you compare the address in `ml_run` |
| `ml_may_send(vs, va, window)` | true when fewer than `window` frames are unacknowledged; `vs` is the next send number, `va` the oldest unacknowledged one, both 0 to 7 |
| `ml_acked(nr, va, vs)` | how many frames the receive number `nr` newly acknowledges; 0 when `nr` is a number that was never sent |

The harness starts `ml_run` in its own thread.

## Terms

| Term | Meaning |
|---|---|
| flag | `7E`, opens and closes a frame. |
| byte stuffing | escaping `7E` and `7D` in a frame (`7D 5E`, `7D 5D`). |
| HDLC | High-Level Data Link Control, the standard behind the rules. |
| check (CRC) | the frame check sequence (FCS), 16 bits after the information. |
| CRC-16/X-25 | the CRC of that check; parameters under "The frame". |
| validator | the trusted grader that reads `reader.log` and judges the checks. |
| address | the byte after the flag naming the meter. |
| control byte | the byte selecting frame kind and carrying `R` and `S`. |
| send number | `S`, also N(S), your information frame count modulo 8, bits 3 to 1. |
| receive number | `R`, also N(R), reader frame count taken in order modulo 8, bits 7 to 5. |
| modulo 8 | counting on 0 to 7, 7 followed by 0. |
| information frame | a frame with control bit 0 clear, carrying part of a message. |
| ready | the frame without information acknowledging frames (control bits `0001`, named `RR` in logs). |
| not ready | the reader's frame without information asking the meter to pause (control bits `0101`, named `RNR`). |
| acknowledge | take reader frames in order; report the next expected in `R`. |
| message | a request or answer: op, length, body. |
| request | reader read message `01 02 reg_hi reg_lo`. |
| answer | meter message to a request: `81 reg_hi reg_lo len_hi len_lo` and the value. |
| damaged frame | a frame whose check does not fit. |
| cut frame | a frame stopping before its check and closing flag. |
| foreign frame | a well-formed frame not addressed to you. |
| window | frames allowed in flight from connect. |
| outstanding | sent and not yet acknowledged. |
| time-out | a fixed wait, or `ml_byte_get`'s wait limit. |
| cumulative | an acknowledgement of the next expected number covers earlier ones too. |
| register | a number read by `ml_reg_read`; short ones are 4 to 8 bytes, long ones 200 to 900. |
| association | connection from connect to disconnect or ending. |
| noise | a plan step with a damaged, foreign or cut frame, expecting no answer. |
| reassemble | join a split request's fields into one message. |
| plan | the reader's steps in one run. |
| void | run the platform could not judge; does not count. |
| burst | frames sent without waiting for an acknowledgement. |
| repeated request | request frame sent again with its old send number; answer `ready` only. |
| good frame | frame with right check and your address, any kind. |
| silence | gap in reader frames: short (1.0 to 1.4 s) must be survived, long (3.1 to 3.5 s) ends the association. |

## The frame

Between two flags `7E` come the address, the control byte, 0 to 64 bytes of information, the check low byte and the check high byte. The 68 bytes between flags are 64 of information and 4 of address, control and check. A frame shorter than 4 bytes, longer than 68 bytes, with a wrong check or ending in `7D` is ignored without an answer. Between flags `7E` is sent as `7D 5E` and `7D` as `7D 5D`. One flag may end a frame and start the next; flags in a row are nothing.

The frame check sequence (FCS) is CRC-16/X-25: polynomial `0x1021` reflected (`0x8408`), start `0xFFFF`, reflected in and out, final XOR `0xFFFF`, over address through end of information. Its value over ASCII `123456789` is `906E`.

<!-- example E1 -->
E1: the bytes `31 32 33 34 35 36 37 38 39` (`123456789`) have `ml_fcs` = `0x906E`.

<!-- example E2 -->
E2: an information frame to address `21` carrying `01 02 10 7E`, send number 0 and receive number 0, is `7e 21 00 01 02 10 7d 5e af d0 7e`; the `7E` of the information is stuffed as `7d 5e`.

<!-- example E3 -->
E3: a connect announcing window 4 and largest information field 48 at address `21` is `7e 21 93 04 30 c8 5f 7e`; its accepted is `7e 21 73 04 30 69 56 7e`.

## The control byte

`R` is the receive number and `S` the send number, both modulo 8.

| Frame | Control | Information | From |
|---|---|---|---|
| connect | `93` | window `01..04`, largest information field, in bytes | reader |
| disconnect | `53` | empty | reader |
| accepted | `73` | connect's two bytes; no information when answering a disconnect | meter |
| refused | `1F` | empty | meter |
| ready (`RR`) | `N(R) N(R) N(R) 0 0 0 0 1` | empty | either |
| not ready (`RNR`) | `N(R) N(R) N(R) 0 0 1 0 1` | empty | reader |
| information | `N(R) N(R) N(R) 0 N(S) N(S) N(S) 0` | part of a message | either |

## Messages

A message in information frames is `op, length, body`, where length is the length of the body in bytes. A read request is `01 02 reg_hi reg_lo`. An answer is `81 reg_hi reg_lo len_hi len_lo` followed by `len` bytes. A message may come in several frames; its length says where it ends. The length is two bytes, so an answer can be longer than 255 bytes and an offset into it needs more than 8 bits.

<!-- example E4 -->
E4: the read request for register `1042` at send 0, receive 0 is `7e 21 00 01 02 10 42 40 2b 7e`; its one-frame answer with the 4 bytes `de ad be ef`, send 0, receive 1, is `7e 21 20 81 10 42 00 04 de ad be ef 90 02 7e`.

<!-- example E5 -->
E5: the same request sent in two frames with the meter's `ready` between is `7e 21 00 01 02 fc 55 7e` (part `01 02`), then `7e 21 21 27 05 7e` (ready, receive number 1), then `7e 21 02 10 42 09 2e 7e` (part `10 42`, send 1).

## The rules

Limits are the validator's, in simulated time, between bytes the reader logged. `ReaderPeer`, the trusted reader, writes `reader.log`, which the validator grades.

- **R1** Every frame you send has flag, address, control, 0 to 64 bytes of information, check low then high, flag, byte stuffing, 4 to 68 bytes between flags, and your address. Limit: exact. Check `framing`, validator, opening flag to closing flag of every frame on `RX`.
- **R2** A connect is answered with `accepted` carrying its two bytes and resetting your send and receive numbers to 0, also while connected; a disconnect is answered with `accepted`. Limit: 100 ms. Check `connect`, validator, last byte of the reader's connect or disconnect frame to first byte of your `accepted` frame.
- **R3** Without a connection, an information or ready frame is answered with `refused`. Limit: 100 ms. Check `connect`, validator, last byte of the reader's frame to first byte of your `refused` frame.
- **R4** A read request is answered with the value read after it. Limit: 100 ms. Check `reads` for a short answer and `long` for a long one, validator, last byte of the reader's last request frame to first byte of your answer frame.
- **R5** A frame that is part of a request is acknowledged with `ready`; the last frame needs no separate `ready`, since the answer carries its `R`, and an extra `ready` before the answer is accepted. The request is answered when whole. Limit: 100 ms. Check `split`, validator, last byte of each request frame to first byte of your `ready` or answer frame.
- **R6** Your frames carry `R`, the number of reader frames taken in order, and `S`, counting your information frames from 0. Limit: exact. Check `sequence`, validator, on every frame you send: `R` against reader frames taken, `S` against your information frames sent.
- **R7** Damaged, cut and foreign frames draw nothing and cost nothing: the next frame is taken. Limit: exact. Check `ignores`, validator, noise step's frame to the next answered read.
- **R8** No information field is longer than the largest announced at connect, in bytes. Every field but an answer's last has 16 bytes or more. Limit: exact. Check `frame-size` and `long`, validator, from the first to the last information byte of every information frame.
- **R9** Never more than `window` frames are unacknowledged at once. Limit: count. Check `window-limit`, validator, from the oldest unacknowledged information frame to the newest sent.
- **R10** While the window is open and more is to be sent, send at once: after a request or acknowledgement the window is full or the message all sent. Limit: 25 ms. Check `window-used`, validator, last byte of the reader's request or acknowledgement frame to last byte of the burst that fills the window.
- **R11** After `not ready`, send no information until `ready`. Limit: exact. Check `not-ready`, validator, from the last byte of the reader's not-ready frame to the first byte of your next information frame.
- **R12** On that `ready`, send again at once everything from its `R`, the last within 25 ms of the first, then go on. A repeated frame carries the current `R` with its old `S`. Limit: 100 ms. Check `not-ready`, validator, last byte of the reader's ready frame to first byte of your resent frame.
- **R13** Frames unacknowledged for 200 ms (timer restarted on a send or when an acknowledgement moves forward, stopped while not ready): send all again, in order, from the oldest; accepted 150 to 350 ms, the last within 25 ms of the first. A repeated frame carries the current `R` with its old `S`. Limit: 200 ms. Check `retransmit`, validator, from the last frame sent or acknowledged to the first resent frame.
- **R14** A repeated request is not answered again (no new `ml_reg_read`, no second answer); send `ready`, which is not judged. Limit: exact. Check `once`, validator, on the repeated request step and `READ` lines.
- **R15** A good frame for you has the right check and your address, of any kind. After 2 s without one the connection is over: send nothing more and refuse until a new connect. After 3.1 to 3.5 s without a frame the reader asks for a register without a connect, and that must be refused; after 1.0 to 1.4 s of silence a request must still be answered; nothing may be sent later than 2.8 s after the reader's last frame. Limit: 2 s. Check `idle-end`, validator, on the silences, from the reader's last frame to your first byte and to the silence.

**The starter.** The untouched starter stops at `host-tests`: `ml_may_send` and `ml_acked` are still stubs, so a graded run shows 2 of 44 points (`build` and `trusted-inputs`) and the rest "not run". Once the host suite is green, the starter's code fails in the model on exactly these checks: `reads`, `split`, `ignores`, `long`, `frame-size`, `window-limit`, `window-used`, `not-ready`, `retransmit`, `once`, `idle-end` (20 seeds). It passes `framing`, `connect`, `sequence` and `run-completes`. The long answer stays incomplete and after 2 s the starter gives the connection up. The graded starter stays 2 of 44.

**Free design choices.** Not prescribed: blocking or polled reads (every 10 ms at the slowest); absolute or relative timers; an explicit `ready` before an answer; one flag or several between frames; information fields from 16 bytes up to the announced; the window sent at once or a frame every few milliseconds; a time-out from about 170 to 300 ms; the idle time by a timer or a look every 100 ms.

### Example E6: a window with one lost frame

<!-- example E6 -->
At step 2 the reader asks for a 620-byte register (window 2, largest field 33). Frames `S=1` and `S=2` go out, the reader acknowledges `R=3`, frame `S=3` is dropped by the reader (`EV dropped`), frame `S=4` follows, `R=3` arrives again, and about 200 ms after the loss the meter repeats `S=3` and `S=4`. Lines of one run's `reader.log`, middle bytes left out (`42` is the control byte of `S=1`; `61` is `ready`, `R=3`):

```
621389 EV step 2 read
621649 TX 7e
621909 TX 2c
622169 TX 22
622429 TX 01
622689 TX 02
622949 TX 12
623209 TX 81
623469 TX a1
623729 TX af
623989 TX 7e
624002 READ 1281 2 620
624114 RX 7e
624114 RX 2c
624115 RX 42
... (2 lines left out)
624115 RX 81
... (32 lines left out)
624124 RX 7e
624153 RX 7e
624153 RX 2c
624154 RX 44
... (35 lines left out)
624163 RX 7e
664384 TX 7e
664644 TX 2c
664904 TX 61
... (2 lines left out)
665684 TX 7e
665722 RX 7e
665722 RX 2c
665722 RX 46
... (37 lines left out)
665732 RX 7e
665732 EV dropped
665761 RX 7e
665761 RX 2c
665761 RX 48
... (35 lines left out)
665770 RX 7e
... (1 lines left out)
705992 TX 7e
706252 TX 2c
706512 TX 61
... (2 lines left out)
707292 TX 7e
... (1 lines left out)
866625 RX 7e
866626 RX 2c
866626 RX 46
... (37 lines left out)
866635 RX 7e
866663 RX 7e
866663 RX 2c
866664 RX 48
... (35 lines left out)
866673 RX 7e
```

### Example E7: not ready and ready

<!-- example E7 -->
At step 3 the reader asks for a 725-byte register; lines of the same run, middle bytes left out:

```
1413033 EV busy
1413293 TX 7e
1413553 TX 2c
1413813 TX c5
... (2 lines left out)
1414593 TX 7e
1500000 STAMP
... (6 lines left out)
2200000 STAMP
2232922 TX 7e
2233182 TX 2c
2233442 TX c1
... (2 lines left out)
2234222 TX 7e
2234260 RX 7e
2234260 RX 2c
2234260 RX 6c
... (35 lines left out)
2234269 RX 7e
```

The control byte is the third byte of a frame. `EV busy` is the reader's `not ready`: control `c5` is `RNR` with `R=6`. The meter sends no information until the reader's `ready` about 0.82 s later (`c1`, `RR` with `R=6`), and at once after it sends again from `S=6`: `6c` is the old `S=6` with the current `R=3`.

## The checks

| Check | Points | What it asks |
|---|---:|---|
| `build` | 1 | the firmware builds |
| `host-tests` | 1 | the pure functions return the right values on the host |
| `trusted-inputs` | 1 | your build left the grader's files alone |
| `run-completes` | 1 | the simulation runs to the end of its plan |
| `framing` | 3 | R1: flag, stuffing, check and address |
| `connect` | 3 | R2, R3: connect, disconnect, refusal |
| `reads` | 3 | R4: short reads return the requested value |
| `split` | 3 | R5: split requests reassembled and acknowledged |
| `sequence` | 3 | R6: send and receive numbers modulo 8 in order |
| `ignores` | 3 | R7: damaged and foreign frames ignored |
| `long` | 3 | R4, R8: long reads returned whole in frames |
| `frame-size` | 2 | R8: fields respect the announced maximum |
| `window-limit` | 3 | R9: no more than the announced window in flight |
| `window-used` | 3 | R10: the announced window is used |
| `not-ready` | 3 | R11, R12: not ready pauses the burst, ready resumes it |
| `retransmit` | 3 | R13: lost frames and acknowledgements retransmitted in time |
| `once` | 2 | R14: repeated request answered without a new register read |
| `idle-end` | 3 | R15: silence ends the association; short silence does not |

When `build` or `host-tests` is red, no simulation runs and the rest are "not run". Every check must pass; points sum to 44.

## How to run

`bash firmware/tests/run.sh` runs the level 1 host cases; `LEVEL=2 bash firmware/tests/run.sh` compiles `src/ml_frame.c` with the `ml_may_send` and `ml_acked` cases too. It compiles only `src/ml_frame.c`; an error in `src/meterlink.c` shows in the build of the grader. The grader builds your firmware, runs the host suite, runs it against the reader in Renode and judges `reader.log`. A run simulates 31 to 37 s. Address, registers, values, faults and times are drawn anew each run; it writes `report.html` and `reader.log` under `/workspace/output/`.

Each `reader.log` line starts with virtual microseconds and a tag: `TX <hex>` reader byte, `RX <hex>` firmware byte, `EV step <i> <kind>` plan step, `EV dropped`, `EV lostack`, `EV busy`, `EV mute` reader faults, `READ <reg> <serial> <len>` your `ml_reg_read` call (register in hex, request number, value length), `STAMP` every 100 ms, `END` end. The report names the first failed event with `t=<us>` and the reason.

Waiting in `ml_byte_get` needs about 18 s, polling about 90 s; a loop that reads the clock at every pass fails `run-completes`. A run is stopped after 280 s of processor time. A run stopped at this limit fails when your firmware used it up: less than a quarter of the run was reached (a loop that reads a register or the clock again and again slows the emulation that much, also when it is short), your processor was found busy for more than half of the time, or the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably busy, so run it again. A reset of the chip starts your firmware again from flash and keeps the RAM; the reader and its log carry on, and the run is not restarted. A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address.

## What the twin cannot see

On this emulator a byte you send takes no time, so bit time, baud rate, byte gaps and half-duplex turn-around are not graded; on a real port they are. The lab's time limits are on simulated time between logged bytes.

## Where to start

1. Implement `ml_may_send` and `ml_acked` in `src/ml_frame.c`: `host-tests`.
2. Cut a long answer into fields of 16 bytes up to the announced maximum: `long`, `frame-size`.
3. Send as much as the window allows as soon as it opens, and never more: `window-limit`, `window-used`.
4. Pause at `not ready`, resend from its `R` on `ready`; repeat outstanding frames after 200 ms: `not-ready`, `retransmit`.
5. Answer a repeated request with `ready` only; end the association after 2 s of silence, refuse until connect and survive the short silence: `once`, `idle-end`, `sequence`.
