# MeterLink, level 2: the window

A three-phase electricity meter has a service port that an inspector's handheld reader uses to read registers by number. The reader has a small buffer: it announces how large a frame may be and how many may be on the way, and sometimes says "not ready". The cable is bad: frames get lost, and the inspector may walk away without saying goodbye. You write the meter's firmware at level 2, "the window": long answers in frames, the announced maximum and window, not ready, retransmission, repeated requests, and the inactivity time-out, starting from the level 1 solution. This statement is the standard: the rules follow High-Level Data Link Control (HDLC) as metering ports use it, and the lab claims no conformance. What this statement does not say is not graded.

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

The grader puts its own copy of the given files in your tree, so changes there have no effect. You write only `src/ml_frame.c` and `src/meterlink.c`. The level 2 starter is a working level 1 solution with `TODO(level 2)` marks where the new work goes.

Functions in `meterlink.h` you call:

| Function | What it does |
|---|---|
| `ml_byte_get(b, wait_us)` | waits up to `wait_us` microseconds for a byte; 0 polls |
| `ml_send(p, n)` | sends `n` bytes and returns when handed over |
| `ml_now_us()` | current simulated time in microseconds |
| `ml_address()` | the meter's own address byte |
| `ml_reg_read(reg, out, max)` | reads register `reg` now into `out`; returns length |

Your pure functions, tested on the host: `ml_fcs`, `ml_build`, `ml_rx_byte`, and at level 2 `ml_may_send(vs, va, window)` and `ml_acked(nr, va, vs)`.

| Function | What it returns |
|---|---|
| `ml_fcs(p, n)` | the check over `n` bytes |
| `ml_build(out, ...)` | writes the whole frame, both flags included, into `out`; returns its length |
| `ml_rx_byte(rx, byte, out)` | takes the next byte from the line; true when that byte completes a good frame, which is then in `out`, whatever its address: you compare the address in `ml_run` |
| `ml_may_send(vs, va, window)` | true when fewer than `window` frames are unacknowledged; `vs` is the next send number, `va` the oldest unacknowledged one, both 0 to 7 |
| `ml_acked(nr, va, vs)` | how many frames the receive number `nr` newly acknowledges; 0 when `nr` is a number that was never sent |

The harness starts `ml_run` in its own thread.

## Terms

| Term | Meaning |
|---|---|
| flag | `7E`, opens and closes a frame. |
| byte stuffing | escaping `7E` and `7D` in a frame (`7D 5E`, `7D 5D`). |
| check (CRC) | the frame check sequence (FCS): the 16-bit CRC after the information, low byte first, detecting damage. |
| address | the byte after the opening flag naming the meter. |
| control byte | the byte selecting frame kind and carrying `R` and `S`. |
| send number | `S`, also N(S), count of your information frames modulo 8, in bits 3 to 1. |
| receive number | `R`, also N(R), count of reader frames taken in order modulo 8, in bits 7 to 5. |
| modulo 8 | counting on 0 to 7, 7 followed by 0. |
| information frame | a frame with control bit 0 clear, carrying part of a message. |
| ready | the frame without information acknowledging information frames (control bits `0001`, named `RR` in logs). |
| not ready | the reader's frame without information asking the meter to pause (control bits `0101`, named `RNR`). |
| acknowledge | take reader frames in order; report the next expected one in `R`. |
| message | a request or answer: op, length, body. |
| request | reader read message `01 02 reg_hi reg_lo`. |
| answer | meter message to a request: `81 reg_hi reg_lo len_hi len_lo` and the value. |
| damaged frame | a frame whose check does not fit its bytes. |
| cut frame | a frame stopping before its check and closing flag; the next flag opens another. |
| foreign frame | a well-formed frame whose address is not yours. |
| window | frames allowed in flight, from the reader's connect. |
| outstanding | sent and not yet acknowledged. |
| time-out | a fixed wait, or `ml_byte_get`'s wait limit. |
| cumulative | an acknowledgement of the next expected number covers earlier ones too. |
| register | a number read by `ml_reg_read`; short ones are 4 to 8 bytes, long ones 200 to 900. |
| association | connection from connect to disconnect or ending. |
| noise | a plan step with a damaged, foreign or cut frame, expecting no answer. |
| reassemble | join the fields of a split request into one message. |
| plan | the reader's steps in one run. |
| void | run the platform could not judge; does not count. |
| burst | frames sent one after another without waiting for an acknowledgement. |
| repeated request | request frame sent again with its old send number; answer `ready` only, no new register read. |
| good frame | frame with right check and your address, any kind. |
| silence | gap in reader frames: short (1.0 to 1.4 s) must be survived, long (3.1 to 3.5 s) ends the association. |

## The frame

Between two flags `7E` come the address, the control byte, 0 to 64 bytes of information, the check low byte and the check high byte. A frame shorter than 4 bytes, longer than 68 bytes, with a wrong check or ending in `7D` is ignored without an answer. Between flags `7E` is sent as `7D 5E` and `7D` as `7D 5D`. One flag may end a frame and start the next; flags in a row are nothing.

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
| accepted | `73` | connect's two bytes; empty for disconnect | meter |
| refused | `1F` | empty | meter |
| ready (`RR`) | `N(R) N(R) N(R) 0 0 0 0 1` | empty | either |
| not ready (`RNR`) | `N(R) N(R) N(R) 0 0 1 0 1` | empty | reader |
| information | `N(R) N(R) N(R) 0 N(S) N(S) N(S) 0` | part of a message | either |

## Messages

A message in information frames is `op, length, body`. A read request is `01 02 reg_hi reg_lo`. An answer is `81 reg_hi reg_lo len_hi len_lo` followed by `len` bytes. A message may come in several frames; its length says where it ends. The length is two bytes, so an answer can be longer than 255 bytes and an offset into it needs more than 8 bits.

<!-- example E4 -->
E4: the read request for register `1042` at send 0, receive 0 is `7e 21 00 01 02 10 42 40 2b 7e`; its one-frame answer with the 4 bytes `de ad be ef`, send 0, receive 1, is `7e 21 20 81 10 42 00 04 de ad be ef 90 02 7e`.

<!-- example E5 -->
E5: the same request sent in two frames with the meter's `ready` between is `7e 21 00 01 02 fc 55 7e` (part `01 02`), then `7e 21 21 27 05 7e` (ready, receive number 1), then `7e 21 02 10 42 09 2e 7e` (part `10 42`, send 1).

## The rules

Limits are the validator's, in simulated time, between bytes the reader logged. Each rule gives its limit, unit, check, who measures it and which bytes. `ReaderPeer`, the trusted reader, writes `reader.log`, which the validator grades.

- **R1** Every frame you send is well formed: flag, address, control, 0 to 64 bytes of information, check low then high, flag, with byte stuffing, 4 to 68 bytes between flags, and your address. Limit: exact. Check `framing`, validator, opening flag to closing flag of every frame on `RX`.
- **R2** A connect is answered with `accepted` carrying its two bytes, with your send and receive numbers starting at 0, also when a connection is still open; a disconnect is answered with `accepted`. Limit: 100 ms. Check `connect`, validator, last byte of the reader's connect or disconnect frame to first byte of your `accepted` frame.
- **R3** Without a connection, an information or ready frame is answered with `refused`. Limit: 100 ms. Check `connect`, validator, last byte of the reader's frame to first byte of your `refused` frame.
- **R4** A read request is answered with the register's value read after the request. Limit: 100 ms. Check `reads` for a short answer and `long` for a long one, validator, last byte of the reader's last request frame to first byte of your answer frame.
- **R5** A frame that is part of a request is acknowledged with `ready`; the last frame needs no separate `ready`, because the answer frame carries its `R`, and an extra `ready` before the answer is accepted. The request is answered when whole. Limit: 100 ms. Check `split`, validator, last byte of each request frame to first byte of your `ready` or answer frame.
- **R6** Your frames carry `R`, the number of reader frames taken in order, and `S`, counting your information frames from 0. Limit: exact. Check `sequence`, validator, on the control byte of every frame you send: `R` against reader frames taken, `S` against your information frames sent.
- **R7** Damaged, cut and foreign frames draw nothing and cost nothing: the next frame is taken. Limit: exact. Check `ignores`, validator, noise step's frame to the next answered read.
- **R8** Fields of 16 bytes or more are expected; smaller ones are not judged. No information field is longer than the largest information field, in bytes, announced in the connect. Limit: exact (the 16 is not judged). Check `frame-size` and `long`, validator, from the first to the last information byte of every information frame.
- **R9** Never more than `window` frames are unacknowledged at once. Limit: count. Check `window-limit`, validator, from the oldest unacknowledged information frame to the newest sent.
- **R10** While the window is open and more is to be sent, send at once: after a request or an acknowledgement the window is full or the message all sent. Limit: 25 ms. Check `window-used`, validator, last byte of the reader's request or acknowledgement frame to last byte of the burst that fills the window.
- **R11** After `not ready`, send no information until `ready`. Limit: exact. Check `not-ready`, validator, from the last byte of the reader's not-ready frame to the first byte of your next information frame.
- **R12** On that `ready`, send again at once everything from its `R`, then go on. Limit: 100 ms. Check `not-ready`, validator, last byte of the reader's ready frame to first byte of your resent frame.
- **R13** Frames unacknowledged for 200 ms, the timer restarted when you send one and when an acknowledgement moves forward and stopped while the reader is not ready: send all of them again, in order, from the oldest; accepted 150 to 350 ms. Limit: 200 ms. Check `retransmit`, validator, from the last frame sent or acknowledged to the first resent frame.
- **R14** A request frame received again is not answered again (no new `ml_reg_read`, no second answer); send `ready` for it, which is not judged. Limit: exact. Check `once`, validator, on the repeated request step and `READ` lines.
- **R15** A good frame for you has the right check and your address, of any kind. After 2 s without a good frame for you, the connection is over: send nothing more and refuse until a new connect. After 3.1 to 3.5 s without a frame the reader asks for a register without a connect, and that must be refused; after 1.0 to 1.4 s of silence a request must still be answered; nothing may be sent later than 2.8 s after the reader's last frame. Limit: 2 s. Check `idle-end`, validator, on the silences, from the reader's last frame to your first byte and to the silence.

**The starter.** The untouched starter stops at `host-tests`: `ml_may_send` and `ml_acked` are still stubs, so a graded run shows 2 of 44 points (`build` and `trusted-inputs`) and the rest "not run". Once the host suite is green, the starter's code fails in the model on exactly these checks: `reads`, `split`, `ignores`, `long`, `frame-size`, `window-limit`, `window-used`, `not-ready`, `retransmit`, `once`, `idle-end` (20 seeds). It passes `framing`, `connect`, `sequence` and `run-completes`. The answer to a long read stays incomplete, the reader waits, and after 2 s the starter gives the connection up. The graded starter stays 2 of 44.

**Free design choices.** Not prescribed: how bytes are taken (blocking with a time-out, or a poll of up to 10 ms); timers absolute or relative; an explicit `ready` before an answer or only its number; one flag or several between frames; the size of information fields from 16 up to the announced; sending the window at once or a frame every few milliseconds; a time-out from about 170 to 300 ms (the statement says 200); the idle timer as a timer or a look every 100 ms.

### Example E6: a window with one lost frame

<!-- example E6 -->
At step 2 the reader asks for a 620-byte register; the connect announced window 2 and largest field 33. Frames `S=1` and `S=2` go out, the reader acknowledges `R=3`, frame `S=3` is dropped by the reader (`EV dropped`), frame `S=4` follows, the reader acknowledges `R=3` again, and about 200 ms after the loss the meter repeats `S=3` and `S=4`. These are lines of the `reader.log` of one run, with the middle of each long frame left out (the control byte is the third byte of a frame: `42` is `S=1`, `61` is `ready` with `R=3`):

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

## The checks

| Check | Points | What it asks |
|---|---:|---|
| `build` | 1 | the firmware builds |
| `host-tests` | 1 | the pure functions return the right values on the host |
| `trusted-inputs` | 1 | your build left the grader's files alone |
| `run-completes` | 1 | the simulation runs to the end of its plan |
| `framing` | 3 | R1: frames have the right flag, stuffing, check and address |
| `connect` | 3 | R2, R3: connect, disconnect and refusal |
| `reads` | 3 | R4: short register reads return the requested value |
| `split` | 3 | R5: split requests are reassembled and acknowledged |
| `sequence` | 3 | R6: sequence numbers are modulo 8 and in order |
| `ignores` | 3 | R7: damaged and foreign frames are ignored |
| `long` | 3 | R4, R8: long register reads are returned whole in frames |
| `frame-size` | 2 | R8: information frames respect the announced maximum |
| `window-limit` | 3 | R9: no more than the announced window is in flight |
| `window-used` | 3 | R10: the announced window is actually used |
| `not-ready` | 3 | R11, R12: not ready pauses the burst and ready resumes it |
| `retransmit` | 3 | R13: lost frames and acknowledgements are retransmitted in time |
| `once` | 2 | R14: a repeated request is answered without reading the register again |
| `idle-end` | 3 | R15: silence gives the association up; short silence does not |

When `build` or `host-tests` is red the run ends there: no simulation runs and the rest are "not run". Every check must pass; points sum to 44.

## How to run

`bash firmware/tests/run.sh` runs the level 1 host cases; `LEVEL=2 bash firmware/tests/run.sh` compiles `src/ml_frame.c` with the `ml_may_send` and `ml_acked` cases as well. The grader builds your firmware, runs the host suite, runs the firmware against the reader in the emulator (Renode) and judges `reader.log`. A run simulates 31 to 37 s. The meter's address, the registers, their values, the faults and the times are drawn again in every run, so nothing of one run can be written into the code. It writes `report.html` and `reader.log` under `/workspace/output/`.

Each `reader.log` line starts with virtual time in microseconds and a tag: `TX <hex>` is a reader byte, `RX <hex>` a firmware byte, `EV step <i> <kind>` a plan step, `EV dropped`, `EV lostack`, `EV busy` and `EV mute` the reader's faults, `READ <reg> <serial> <len>` your call to `ml_reg_read` (register in hex, the number of the reader's request, the value's length), `STAMP` every 100 ms, `END` the end. The report names the first failed event with `t=<us>` and the reason.

A run is stopped after 40 s of processor time. Firmware that never sleeps is stopped at about a tenth of level 2's plan and fails `run-completes`; wait in `ml_byte_get` with a time-out.

## What the twin cannot see

On this emulator a byte you send takes no time. So bit time and baud rate, the gap between your bytes and the turn-around of a half-duplex optical head are not graded and you need none of them here; on a real port you would. The lab's time limits are on the simulated time between bytes it has logged.

## Where to start

1. Implement `ml_may_send` and `ml_acked` in `src/ml_frame.c`; `LEVEL=2 bash firmware/tests/run.sh` turns `host-tests` green.
2. Cut a long answer into fields of at most the announced maximum and at least 16 bytes, the last one with the rest; `long` and `frame-size` turn green.
3. Send as much as the window allows as soon as it opens, and no more than the window is outstanding; `window-limit` and `window-used` turn green.
4. Stop at `not ready` and send again at once from its `R` on `ready`; `not-ready` turns green.
5. Repeat all outstanding frames from the oldest after 200 ms, restarting the timer on a send or an acknowledgement and stopping it while not ready; `retransmit` turns green.
6. A repeated request frame gets `ready` only and no new register read; `once` turns green.
7. Give the connection up after 2 s without a good frame, refuse until a new connect and survive the short silence; `idle-end` and `sequence` turn green.
