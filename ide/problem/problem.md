# TurnKeeper, level 1: take your turn

**This statement is the standard.** The fan-coil controller of a stairwell landing (one STM32F4
Discovery, Zephyr 4.4.1) sits on the office RS-485 bus with other controllers. No station is the
master: whoever holds the token talks. The controller takes its turn, passes the token on and
answers when it is polled or asked for a value.

**Terms.** BACnet is a standard protocol for building automation. MS/TP (Master-Slave/Token-Passing)
is BACnet's serial link: the stations pass one token round the bus and only its holder may talk.
A CRC (cyclic redundancy check) is a check value computed from the bytes of a frame; a receiver
computes it again and compares, and a changed byte nearly always changes it. A reflected CRC takes
the bits lowest first (shifts right); its polynomial is written the same reflected way, for example
`0x8408` for the 16-bit check. One byte through a reflected CRC, with `poly` the reflected polynomial:

    crc ^= byte
    repeat 8 times:
        if bit 0 of crc is 1: crc = (crc >> 1) ^ poly
        else: crc = crc >> 1

The rules are *in the style of* MS/TP, BACnet's token-passing serial link. Every number you need is
here, and the lab grades these rules, not the real standard. The constants come from an open
implementation, not from the standard's text. Known differences:

- addresses are 0..15 (the standard: 0..127);
- a sender waits 25 to 30 ms for the next station (standard 20, up to 35);
- a reply is due in 250 ms;
- a cut frame is dropped after 60 ms of silence (standard: 60 bit times);
- the rule for a master that is alone (level 2) is this lab's own;
- no extended frames, no zero configuration, no automatic baud rate; the payload is not BACnet's;
  no rule is stated in bit times.

## What you write

`src/tk_frame.c` (the frame codec: pure functions) and `src/turnkeeper.c` (`tk_run`, your node).
Everything else is given and replaced before the build: `include/turnkeeper.h` is the interface.
`tk_bus_get` gives you each received byte with the time the interrupt took it, `tk_bus_send` sends,
`tk_address` and `tk_successor` tell who you are and whom you pass the token to,
`tk_point_read` reads a sensor point, `tk_outbox_get` gives the next queued report.
`tk_point_read` may be called from any thread; each call makes its caller sleep.

Check the codec without the simulation: `bash tests/run.sh`.

## A frame

`55 FF`, type, destination, source, length high, length low, header check; if the length is not 0:
the data, data check low byte, data check high byte.

- Header check: CRC-8, reflected polynomial `0x81`, start `0xFF`, over type to length, sent inverted.
- Data check: CRC-16, reflected `0x8408`, start `0xFFFF`, over the data, sent inverted, low byte first.
- Types: 0 token, 1 poll for master, 2 reply to poll, 5 data expecting reply (a request), 6 data,
  7 reply postponed.
- A frame for you carries at most 16 data bytes. A longer one is never for you, whatever its address:
  count through its data and both check bytes without looking inside, and deliver nothing. Frames for
  others are up to 501 bytes long.

`tk_header_crc` and `tk_data_crc` return the check value **before** the inversion.

| Function | Examples |
|---|---|
| `tk_header_crc` (shown inverted, as on the bus) | `00 05 03 00 00` -> `fa`; `01 03 08 00 00` -> `28`; `05 03 08 00 03` -> `37` |
| `tk_data_crc` (on the bus: inverted, low first) | `01 12 07` -> `8e 4e`; `81 12 07 0b ea` -> `48 94`; `10 2a 01` -> `93 8c` |
| `tk_frame_build` | token 3->5 `55 ff 00 05 03 00 00 fa`; poll 8->3 `55 ff 01 03 08 00 00 28`; request 8->3, point `0x12`, tag 7: `55 ff 05 03 08 00 03 37 01 12 07 8e 4e` |
| `tk_rx_byte` | that request byte by byte -> type 5, destination 3, source 8, data `01 12 07`; its last byte changed -> nothing; 130 ms of silence after byte 5 -> nothing |

`tk_rx_byte` takes one byte and its time and returns true when `out` holds a whole, correct frame.

## The application

A request is a type 5 frame with the data `01 point tag`. Your answer is a type 6 frame to the
requester with the data `81 point tag value_hi value_lo`, the value read for this request. A report
from the queue is a type 6 frame to the address the queue gives, with the data as given.

A slow point (`0x80`..`0xFF`; the runs ask for `0x80`..`0xEF`) cannot be read in time:
`tk_point_read` sleeps about 300.5 ms for it. Answer such a request at once with Reply Postponed
(type 7, no data) and send the value later, while you hold the token, as a type 6 frame with the same
data as any other answer. Two requests for slow points can be waiting at once.

At most six of your tokens may pass while a report is queued or a slow answer is ready; which of the
two goes first is yours to choose. A broadcast request is a request to address 255 and is ignored (R8).

## Requirements

| # | Requirement | Limit | Where the number comes from | Check |
|---|---|---|---|---|
| R1 | Frames you send are well formed, with your address as source | exact | the frame format above | `frame-check` |
| R2 | You send only while you hold the token, or in answer to a poll or request for you | order | the rule of a token bus | `turn` |
| R3 | Your first byte within 15 ms of a token for you; then the token goes on to your successor | 15 ms | MS/TP's usage delay | `token` |
| R4 | At most one data frame of your own per token: a queued report or a postponed value, not both | 1 | MS/TP's default of one frame per turn | `one-frame` |
| R5 | A poll for you is answered within 15 ms | 15 ms | MS/TP's usage delay | `poll-answer` |
| R6 | A request for you is answered, with a value read after the request, within 250 ms | 250 ms | MS/TP's reply delay | `reply` |
| R7 | A queued report is sent once, while you hold the token (before you pass it on) | at most 6 tokens of yours pass while it waits | this lab's count, with room over what a correct node needs | `outbox` |
| R8 | A frame with a wrong header or data check, a frame for another station, a broadcast request and anything inside another frame's data draw nothing | exact | the rule of a token bus | `ignores` |
| R9 | An unfinished frame is dropped after a silence of your choice between 20 and 90 ms (the reference uses 60 ms) | gaps of 2 to 12 ms inside a frame are kept, 130 to 200 ms are dropped | this lab's number | `frame-gap` |
| R14 | A request for a slow point is answered with Reply Postponed | 250 ms | MS/TP's reply delay | `postponed` |
| R15 | Its data then goes out while you hold the token, once it is ready, with a value read after the request | at most 6 tokens of yours pass while it is ready | this lab's count, the same as R7's | `deferred` |
| R17 | Your node waits without keeping the processor busy: it is idle for at least half of the run | the instructions executed are at most half of those a processor that is never idle executes in the time simulated | this lab's limit: a node that waits in blocking calls or sleeps uses a few percent, a loop that never sleeps 100 % | `idle` |

## The run

The other stations are a model. Level 1 is 8 virtual seconds, and the times are drawn anew for
every evaluation. In a run three other masters pass the token round; they ask you for values (six
requests, three of them for slow points, two of those at the same instant from one station); they
send frames that owe nothing (a token and a poll with a wrong header check, a request with a wrong
data check, a broadcast request, a request and a poll for another
station, a 300-byte frame with a token frame inside its data); they send frames with a silence inside
them (short ones you must keep, long ones you must drop, with a poll for you after); they poll you
a few more times; and the report queue fills seven times, twice at once at the end.

## `bus.log`

Every line starts with the virtual time in microseconds.

| Line | Meaning |
|---|---|
| `TX <station> <hex>` | one byte of another station, at the end of its 260 us on the wire |
| `RX <hex>` | one byte of yours; `busy` if it fell inside another station's frame |
| `EV <kind> ...` | something that happens by the plan, or a station's recovery: `noise <what>`, `req <seq> <point> <station>`, `keep` (a request with a kept silence), `cut` and `cutpoll` (dropped frames), `regen <station>` (it had to make a new token) |
| `READ <point> <value>` | you fetched the value of a point you asked for |
| `STAMP` | every 100 ms of the model's clock |
| `LOAD <n> <mips>` | with each `STAMP`: instructions your processor has executed so far, and its million instructions a second |
| `END` | the end of the plan |

## The checks, and which to read first

One mistake often fails several checks. Read them in this order and fix the first one that fails:

1. `build`: your two files build.
2. `host-tests`: the codec gives the stated values (the same kind of cases as `tests/run.sh`, drawn anew).
3. `trusted-inputs`: the grader's files are unchanged.
4. `run-completes`: the simulation reaches the end of its plan.
5. `idle` (R17): the processor is idle for at least half of the run.
6. `frame-check` (R1)
7. `ignores` (R8)
8. `turn` (R2)
9. `token` (R3)
10. `poll-answer` (R5)
11. `reply` (R6)
12. `postponed` (R14)
13. `deferred` (R15)
14. `outbox` (R7)
15. `one-frame` (R4)
16. `frame-gap` (R9)

A red host suite ends the evaluation before the simulation. Every reason names the event and its
time: look for that time in `bus.log` (in the output folder).

**Stopping a run.** A run is stopped and fails when your processor has been busy more than 90 %
of the virtual time so far (looked at every tenth of the run). Firmware that sleeps between
events stays far below that: the reference is busy about 2 % of the time. A run also ends at
once, and fails, when your code jumps to an address where the chip has neither RAM nor flash;
the report names the address. A run may use 50 s of processor time of the emulator (the
reference has needed up to 12.6 s). A run stopped at this limit fails when your firmware used
it up: no look was reached (some loops that never sleep slow the emulation that much), your
processor was found busy for more than half of the time (R17), or the run got stuck later in a
loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading
machine was probably busy, so run it again. R17 still grades the whole run, by the
instructions your processor executed; these limits only end a run early.

**Waiting (R17).** The bench counts the instructions the processor executes (the `LOAD` lines of
`bus.log`); a sleeping processor executes none. `idle` compares their number between the first and
the last `STAMP` with what a never-idle processor executes in that time. Wait in a blocking call or
a sleep: `tk_bus_get` with `K_NO_WAIT` is allowed only in a thread that also sleeps.

## What this twin cannot see

On this emulator a UART byte you send takes no time: a 21-byte frame is handed over in about
5 us. So collisions, byte times, the turnaround delay (40 bit times, about 1 ms), the gap between
your bytes and the RS-485 driver enable are not graded and you need none of them here; on a real
board you would. The other stations' bytes take 260 us each. Noise below a byte does not exist. A
slow sensor read takes about 300.5 ms.
