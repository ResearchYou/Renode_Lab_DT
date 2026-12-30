# MeterLink, level 1: frames and answers

An electricity meter's service port lets an inspector's handheld reader read registers by number. The reader announces how large a frame may be and how many may be on the way, and sometimes says "not ready". The cable is bad: frames get lost, and the inspector may walk away without saying goodbye. You write the meter's firmware at level 1, "frames and answers": codec, connect and disconnect, refusal, request reassembly, one-frame answers, and ignoring damaged and foreign frames. This statement is the standard: the rules are in the style of HDLC as metering ports use it, and the lab claims conformance to none.

## What you get

| File | Whose |
|---|---|
| `firmware/src/ml_frame.c` | **yours**: `ml_fcs`, `ml_build`, `ml_rx_byte` |
| `firmware/src/meterlink.c` | **yours**: `ml_run` |
| `firmware/include/meterlink.h` | given: constants, structs, declarations |
| `firmware/src/main.c`, `firmware/src/ml_io.c` | given: thread, UART, interrupt, registers |
| `firmware/prj.conf`, `firmware/boards/stm32f4_disco.overlay`, `firmware/CMakeLists.txt` | given: build |
| `firmware/tests/` | given: host suite |
| `renode/README.md` | given: hardware, log |

The grader puts its own copy of the given files in your tree, so changes there have no effect. You write only the two `src` files.

Functions in `meterlink.h` you call:

| Function | What it does |
|---|---|
| `ml_byte_get(b, wait_us)` | waits up to `wait_us` microseconds for a byte; 0 polls |
| `ml_send(p, n)` | sends `n` bytes and returns when they are handed over |
| `ml_now_us()` | simulated time in microseconds |
| `ml_address()` | the meter's own address byte |
| `ml_reg_read(reg, out, max)` | reads register `reg` now into `out`; returns length |

Your pure functions, tested on the host: `ml_fcs`, `ml_build`, `ml_rx_byte`.

| Function | What it returns |
|---|---|
| `ml_fcs(p, n)` | the check over `n` bytes |
| `ml_build(out, ...)` | writes the whole frame, both flags included, into `out`; returns its length |
| `ml_rx_byte(rx, byte, out)` | takes the next byte from the line; true when that byte completes a good frame, which is then in `out`, whatever its address: you compare the address in `ml_run` |

The harness starts `ml_run` in its own thread.

## Terms

| Term | Meaning |
|---|---|
| flag | `7E`, the byte that opens and closes a frame. |
| byte stuffing | escaping `7E` as `7D 5E` and `7D` as `7D 5D` inside a frame, undone at the receiver. |
| check (CRC) | the 16-bit CRC after the information, low byte first, detecting damage. |
| address | the byte after the opening flag naming the meter. |
| control byte | the byte after the address selecting the frame kind and carrying `R`, `S`. |
| send number | `S`, also written N(S), count of your information frames modulo 8, in bits 3 to 1. |
| receive number | `R`, also written N(R), count of reader frames taken in order modulo 8, in bits 7 to 5. |
| modulo 8 | counting on 0 to 7, so 7 is followed by 0. |
| information frame | a frame with control bit 0 clear, carrying part of a message. |
| ready | the frame without information that acknowledges information frames (control bits `0001`, named `RR` in the log texts). |
| not ready | the reader's frame without information that asks the meter to pause (control bits `0101`, named `RNR`). |
| acknowledge | take reader frames in order; report the next expected one in `R`. |
| message | a request or answer: op, length, body. |
| request | the reader's read message `01 02 reg_hi reg_lo`. |
| answer | the meter's message to a request: `81 reg_hi reg_lo len_hi len_lo` and the value. |
| damaged frame | a frame whose check does not fit its bytes. |
| cut frame | a frame that stops before its check and closing flag; the next flag you see opens another frame. |
| foreign frame | a well-formed frame whose address is not yours. |
| window | the number of frames allowed in flight, from the reader's connect. |
| outstanding | sent and not yet acknowledged. |
| time-out | a fixed wait before acting, or `ml_byte_get`'s wait limit. |
| cumulative | an acknowledgement of the next expected number covers earlier unacknowledged frames too. |
| register | a numbered value read by `ml_reg_read`; short ones are 4 to 8 bytes. |
| association | the connection from connect to disconnect or ending. |
| noise | a plan step with a damaged, foreign or cut frame expecting no answer. |
| reassemble | join the fields of a split request into one message. |
| plan | the reader's steps in one run. |
| void | a run the platform could not judge; it does not count. |

## The frame

Between two flags `7E` come the address, the control byte, 0 to 64 bytes of information, the check low byte and the check high byte. A frame shorter than 4 bytes, longer than 68 bytes, with a wrong check or ending in `7D` is ignored without an answer. Between flags `7E` is sent as `7D 5E` and `7D` as `7D 5D`. One flag may end a frame and start the next; flags in a row are nothing.

The check is CRC-16/X-25: polynomial `0x1021` reflected (`0x8408`), start `0xFFFF`, reflected in and out, final XOR `0xFFFF`, over address through end of information. Its value over ASCII `123456789` is `906E`.

<!-- example E1 -->
E1: the bytes `31 32 33 34 35 36 37 38 39` (`123456789`) have `ml_fcs` = `0x906E`.

<!-- example E2 -->
E2: an information frame to address `21` carrying `01 02 10 7E`, send number 0 and receive number 0, is `7e 21 00 01 02 10 7d 5e af d0 7e`; the `7E` of the information is stuffed as `7d 5e`.

<!-- example E3 -->
E3: a connect announcing window 4 and largest field 48 at address `21` is `7e 21 93 04 30 c8 5f 7e`; its accepted is `7e 21 73 04 30 69 56 7e`.

## The control byte

`R` is the receive number and `S` the send number, both modulo 8.

| Frame | Control | Information | From |
|---|---|---|---|
| connect | `93` | window `01..04`, largest field in bytes | reader |
| disconnect | `53` | empty | reader |
| accepted | `73` | connect's two bytes; empty for disconnect | meter |
| refused | `1F` | empty | meter |
| ready | `R R R 0 0 0 0 1` | empty | either |
| not ready | `R R R 0 0 1 0 1` | empty | reader |
| information | `R R R 0 S S S 0` | part of a message | either |

## Messages

A message in information frames is `op, length, body`. A read request is `01 02 reg_hi reg_lo`. An answer is `81 reg_hi reg_lo len_hi len_lo` followed by `len` bytes. A message may come in several frames; its length says where it ends.

<!-- example E4 -->
E4: the read request for register `1042` at send 0, receive 0 is `7e 21 00 01 02 10 42 40 2b 7e`; its one-frame answer with the 4 bytes `de ad be ef`, send 0, receive 1, is `7e 21 20 81 10 42 00 04 de ad be ef 90 02 7e`.

<!-- example E5 -->
E5: the same request sent in two frames with the meter's `ready` between is `7e 21 00 01 02 fc 55 7e` (part `01 02`), then `7e 21 21 27 05 7e` (ready, receive number 1), then `7e 21 02 10 42 09 2e 7e` (part `10 42`, send 1).

## The rules

Limits are the validator's, in simulated time, between bytes the reader logged. Each rule gives its limit, unit, check, who measures it and which bytes. `ReaderPeer`, the trusted reader, writes `reader.log`, which the validator grades.

- **R1** Every frame you send is well formed: flag, address, control, 0 to 64 bytes of information, check low then high, flag, with byte stuffing, 4 to 68 bytes between flags, and your address. Limit: exact. Check `framing`, validator, opening flag to closing flag of every frame on `RX`.
- **R2** A connect is answered with `accepted` carrying its two bytes, with your send and receive numbers starting at 0; a disconnect is answered with `accepted`. Limit: 100 ms. Check `connect`, validator, last byte of the reader's connect or disconnect frame to first byte of your `accepted` frame.
- **R3** Without a connection, an information or ready frame is answered with `refused`. Limit: 100 ms. Check `connect`, validator, last byte of the reader's frame to first byte of your `refused` frame.
- **R4** A read request is answered with the register's value read after the request. Limit: 100 ms. Check `reads`, validator, last byte of the reader's last request frame to first byte of your answer frame.
- **R5** A frame that is part of a request is acknowledged with `ready`; the request is answered when whole. Limit: 100 ms. Check `split`, validator, last byte of the request frame to first byte of your `ready` frame.
- **R6** Your frames carry `R`, the number of reader frames taken in order, and `S`, counting your information frames from 0. Limit: exact. Check `sequence`, validator, on the control byte of every frame you send: `R` against reader frames taken, `S` against your information frames sent.
- **R7** Damaged, cut and foreign frames draw nothing and cost nothing: the next frame is taken. Limit: exact. Check `ignores`, validator, noise step's frame to the next answered read.

**Free design choices.** Not prescribed: how bytes are taken (blocking with a time-out, or a poll of up to 10 ms); timers absolute or relative; an explicit `ready` before an answer or only its number; one flag or several between frames.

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

When `build` or `host-tests` is red the run ends there: no simulation runs and the rest are "not run". Every check must pass; the points sum to 22.

## How to run

`bash firmware/tests/run.sh` compiles `src/ml_frame.c` on your computer and runs the host cases. The grader builds your firmware, runs the host suite, runs the firmware against the reader in the emulator (Renode) and judges `reader.log`. A run simulates about 8 s. The meter's address, the registers, their values and the times are drawn again in every run, so nothing of one run can be written into the code. It writes `report.html` and `reader.log` under `/workspace/output/`.

Each `reader.log` line starts with virtual microseconds and a tag: `TX <hex>` is a reader byte, `RX <hex>` a firmware byte, `EV step <i> <kind>` a plan step, `EV dropped`, `EV lostack`, `EV busy` and `EV mute` the reader's faults, `READ <reg> <serial> <len>` your call to `ml_reg_read` (register in hex, the number of the reader's request, the value's length), `STAMP` every 100 ms, `END` the end.

A run is stopped after 40 s of processor time on the grading machine. With firmware that waits in `ml_byte_get` a level 1 run needs about 6 s of it; with firmware that polls in a loop and never sleeps it needs about 18 s, and at level 2 such firmware is stopped and fails `run-completes`. So wait in `ml_byte_get` with a time-out.

## What the twin cannot see

On this emulator a byte you send takes no time. So bit time and baud rate, the gap between your bytes and the turn-around of a half-duplex optical head are not graded and you need none of them here; on a real port you would. The lab's time limits are on the simulated time between bytes it has logged.

## Where to start

1. Write `ml_fcs`, `ml_build`, `ml_rx_byte`; `bash firmware/tests/run.sh` turns `host-tests` green.
2. In `ml_run`, answer connect and disconnect with `accepted`, resetting numbers at connect; refusing without a connection turns the rest of `connect` green.
3. Reassemble a request, acknowledge each request frame with `ready`, answer a whole read in one information frame from `ml_reg_read`; `reads` and `split` turn green.
4. Number frames with `R` and `S` modulo 8; `sequence` turns green.
5. Ignore wrong address, wrong check, short, too long and cut frames; `framing` and `ignores` turn green; waiting in `ml_byte_get` without spinning keeps `run-completes` green.
