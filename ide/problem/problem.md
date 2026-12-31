# QuietTick, level 1: a meter logger that waits

A gas-meter logger on a lamp post runs for months on one battery. It counts the meter's pulses,
reads a temperature on a fixed period and answers a concentrator only when it is asked. What
matters is what it does when there is nothing to do. The board is one STM32F4 Discovery with
Zephyr 4.4.1 and 2000 kernel ticks a second.

## What you write

Two files of `firmware/`: `src/meter_pure.c` (the pure functions) and `src/app.c` (`app_run()`,
called by `main`, which never returns). Everything else is given and replaced before the build;
`app.conf` is given empty at this level and a changed one is not taken. `include/meter.h` is the
interface:

| Given function | What it does |
|---|---|
| `meter_period_ticks()` | the measurement period, in ticks |
| `meter_start()` | tells the bench you are ready; returns `t0`, the first grid instant, in ticks |
| `meter_temp_read()` | one temperature sample, 0.01 C; each call takes the next value |
| `meter_pulses_take()` | pulses since the last call; reading clears the register and allows the next pulse interrupt |
| `meter_send(frame, len)` | sends bytes to the concentrator |
| `meter_on_pulse(cb)` | `cb` runs in interrupt context when the pulse line rises |
| `meter_on_byte(cb)` | `cb` runs in interrupt context for each received byte |

The pulse line is a level line: the given interrupt masks it before it calls you, and
`meter_pulses_take()` unmasks it. The register holds at most 15, so take it soon.

## Frames

| Frame | Bytes (multi-byte values little-endian) |
|---|---|
| request, 7 | `7E`, command (1 read, 2 set period), argument u16 (ms), nonce u16, CRC-8 of the six before |
| answer, 11 | `7F`, command, nonce u16, pulses u32 (since boot), temperature i16, CRC-8 of the ten before |

CRC-8: polynomial `0x07`, initial value 0, not reflected. The seven bytes of a request arrive 87 us
apart. At this level the bench sends read requests only.

## Requirements and where the numbers come from

1. **Answers** (`answers`). Every request is answered exactly once, with its nonce and command and a
   right check value, never before its last byte; nothing else is sent. From the frames above.
2. **Deadline** (`answer-deadline`). The first answer byte comes within 2000 us of the request's last
   byte. 2000 us is four ticks: far more than a firmware that is woken needs, less than one that looks
   every few milliseconds.
3. **Pulses** (`pulse-count`). The count is every pulse up to the request (one raised in the last 20 us
   may be left out) and at most every pulse up to your answer.
4. **Temperature value** (`temp-value`). The answer carries the last temperature you read (one read
   between the request and the answer may be used).
5. **Grid** (`temp-grid`). The temperature is read exactly once for each instant `t0 + n * period`,
   from 600 us before to 2000 us after it, and at no other time. 600 us covers the drift of the kernel
   clock in 30 s (about 300 us) twice; 2000 us is four ticks.
6. **Idle** (`idle-cost`). Over the quiet windows together, when no pulse or byte arrives, the
   processor executes at most 600 000 instructions a second, while you answer at least 90 % of the
   requests and make at least half of the reads. A ticking kernel asleep with one timer costs about
   306 000 a second; a loop that wakes every millisecond to look costs about 877 000. Also, no 100 ms
   may hold more than 2 000 000 instructions, else the bench stops the processor: do not busy-wait and
   do not spin.
7. **Build and pure functions** (`build`, `host-tests`), and the grader's own files unchanged
   (`trusted-inputs`). `run-completes` says that the 30 s were flown.

## The pure functions

| Call | Result |
|---|---|
| `meter_crc8("123456789", 9)` | `0xF4` |
| `meter_crc8({00 01}, 2)`, `meter_crc8({7E 01 00 00 34 12}, 6)` | `0x07`, `0xDB` |
| `meter_parse_request(7E 01 00 00 34 12 DB)` | true: read, nonce `0x1234` |
| `meter_parse_request(7E 02 DC 05 EF BE F8)` | true: set period, argument 1500, nonce `0xBEEF` |
| `meter_parse_request(7E 01 00 00 34 12 DA)` | false |
| `meter_build_answer` (read, `0x1234`, 0, 2150) | `7F 01 34 12 00 00 00 00 66 08 14` |
| `meter_build_answer` (read, `0xBEEF`, 187, -525) | `7F 01 EF BE BB 00 00 00 F3 FD 41` |
| `meter_build_answer` (period, `0x0001`, 70000, 0) | `7F 02 01 00 70 11 01 00 00 00 D5` |
| `meter_grid_next` (origin 3, period 2000) at 0, 3, 6003 | 3, 2003, 8003 |

`bash tests/run.sh` checks your functions on the host in a second. The grader runs these cases and
more. (`meter_grid_change` belongs to level 2.)

## What happens in a run

The run is 30 virtual seconds. The period (800 to 2000 ms, never 1000), the temperatures, the nonces
and the times of everything are drawn from a seed. The bench repeats, several times: a long quiet
stretch with one request somewhere inside it; a burst of pulses, some of them a few microseconds
apart, in every other burst with a request among them; a few single pulses; a few requests close
together. A last request comes near the end. A few times in a run, at least once in a quiet
stretch, two or three pulses are raised at one instant: the line rises once and the register goes up
by two or three. Nothing is announced: your firmware only sees the interrupts, the bytes and the two
registers.

## The log, `peer.log`

Each line is `<time in us> <kind> ...`, written by the bench in virtual time.

| Line | Meaning |
|---|---|
| `MODEL ... period_ms=P` | the run's start |
| `PERRD`, `START` | you read the period; you called `meter_start()` |
| `REQ i= k= b=` | the bench sends byte `k` of request `i` |
| `ANS b=` | a frame you sent, at the time of its first byte |
| `EDGE` / `PRD n=` | a pulse was raised / you read the pulse register and got `n` |
| `TEMPRD v=` | you read the temperature |
| `OVF` | a pulse was lost: the register was full |
| `SAMPLE instr=` | every 100 ms: instructions executed so far |
| `WIN n open/close instr=`, `BWIN ...` | the edges of a quiet window and of a burst |
| `CUT ... reason=` | more than 2 000 000 instructions in 100 ms: the processor was stopped |
| `END` | the end of the run |

## Running, reading the report

`./run.sh run --rm -e QT_SEED=1 digital-twin` (or Run in the IDE) builds, tests and flies the run at seed 1; see
`renode/README.md`. Every failing check names the request or read, what was measured, the limit and
the time to look for in `peer.log`. When several checks fail, read them in this order: `build`,
`host-tests`, `run-completes`, `idle-cost` (a stopped processor explains everything after it), then
`answers`, `temp-grid`, `pulse-count`, `temp-value`, `answer-deadline`.

The bench stops the processor after more than 2 000 000 instructions in 100 ms and `idle-cost`
fails. A run also ends at once, and fails, when your code jumps to an address where the chip has
neither RAM nor flash; the report names the address. A run may use 50 s of processor time of the
emulator (the reference has needed up to 14.2 s). A run stopped at this limit before half of its
30 virtual seconds fails: some loops that never sleep slow the emulation that much. Stopped at half
or later, it is not judged: the grading machine was probably busy, so run it again.

## What the twin cannot see

The bench does not count an empty loop that jumps to itself: a firmware that works from its
interrupts and leaves `main` in `for (;;);` looks asleep here at level 1. On a real board that loop
keeps the processor awake all the time and empties the battery far sooner, so a thread with nothing
to do must block. The instruction count is a measure of the time the processor was awake, not a
current or a battery life.

## Where to start

Make the pure functions pass `tests/run.sh`. Then, before any code, list what can wake your
firmware and what each of them asks you to do. Hints are available from your instructor.
