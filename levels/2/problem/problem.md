# QuietTick, level 2: deeper sleep, cheap bursts, a new period

You have solved level 1, or you are given a solution of it: the `firmware/` you start from is
correct for level 1. The same logger now has to last much longer on its battery, the
concentrator may change the measurement period while the device runs, and some requests ask
for their answer later. The frames, the given functions, the grid, the run, `peer.log` and
`renode/README.md` are as at level 1.

Three terms used below. A **burst** is a group of pulses the bench raises close together in one
interval (the log marks it `BWIN`). A **quiet window** is an interval the bench keeps free of
pulses and request bytes (the log marks it `WIN`), where the cost of doing nothing is measured.
A **tickless kernel** is a kernel with the periodic tick turned off, so the processor sleeps
until the next event or timer instead of waking on every tick.

## What is new

1. **Idle** (`idle-cost`). Over the quiet windows together the processor executes at most 18 000
   instructions a second (level 1: 600 000), while you answer at least 90 % of the requests and make
   at least half of the reads. A ticking kernel costs about 306 000 a second doing nothing. Asleep
   with the periodic tick off it costs about 2 300, with something waking every 100 ms about 7 400,
   every 20 ms about 24 500.
2. **Bursts** (`pulse-cost`). In a burst of pulses, a pulse costs at most 5000 instructions beyond
   your own idle rate, and nine tenths of a burst's pulses are read during it. A pulse interrupt that
   only reads the register costs about 80; work that grows with everything seen so far does not stay
   under the limit.
3. **Period change** (`period-change`). Once, in a quiet stretch, a request with command 2 carries a
   new period in ms. It is answered like every request (within 2000 us). The next instant of the old
   grid is still read; every instant after it is one new period after the one before. No instant is
   lost, doubled or added.
4. **Deferred answers** (`deferred-deadline`). A request with command 3 asks for its report
   later: its argument is `t` in milliseconds. Its answer must not be sent before `t` has passed
   since the request's last byte, and its first byte must be sent within 1600 us after that
   instant: if the last byte arrived at time `tr`, the first answer byte lies from `tr + t` to
   `tr + t + 1600 us`. A firmware that answers at once is early; one that answers much later is
   late. The check names the request and, in `peer.log`, the last request byte and the first
   answer byte. Two command-3 requests may be pending at once and their windows may overlap; both
   are answered once, in order of their due instants, and while they wait the temperature grid,
   the period command, the pulses and the deadlines of ordinary requests go on. `answer-deadline`
   judges immediate requests (read and period), not command 3. The frame is
   `7E 03 t_lo t_hi nonce_lo nonce_hi CRC8` (t little-endian in ms) and its answer is the ordinary
   11-byte answer with command 3, the pulses and the last temperature read at the answer time.
   The bench adds no register and no new log line for this command.
5. Requests during a burst and in the middle of a quiet stretch of several seconds are still answered
   within 2000 us (`answer-deadline`), and `answers`, `pulse-count`, `temp-value`, `temp-grid`,
   `run-completes`, `build`, `host-tests` and `trusted-inputs` are judged as at level 1. `temp-grid`
   covers the old grid, `period-change` everything from the first instant of the new one.

## What you may change

`src/meter_pure.c`, `src/app.c` and `app.conf`. `app.conf` may hold blank lines, comments and one
option, `CONFIG_TICKLESS_KERNEL=y` or `=n`; any other line fails `build`, and the report names it.

## The new pure function

`meter_grid_change(grid, now, period)` changes `grid` when the command arrives at `now`: the next
instant of the old grid becomes the new origin, and `period` the new period.

| Grid (origin, period) | now | new period | new origin |
|---|---:|---:|---:|
| (3, 2000) | 5000 | 3000 | 6003 |
| (3, 2000) | 2002 | 1600 | 2003 |
| (10, 1600) | 10 | 4000 | 1610 |

`bash tests/run.sh` checks it on the host; the level 1 cases must stay right.

## The deferred queue's pure functions

The pending answers are kept in `meter.h`'s `struct meter_defer` (`nonce` and due tick `due`);
`METER_DEFER_MAX` is 4. Two functions are yours:

```c
int meter_defer_insert(struct meter_defer *q, int n, int cap,
                       uint16_t nonce, int64_t due);
bool meter_defer_take(struct meter_defer *q, int *n, int64_t now,
                      uint16_t *nonce);
```

`meter_defer_insert` inserts `(nonce, due)` keeping the queue sorted by `due` and returns the new
count (`n` unchanged and the queue untouched when `n >= cap`). `meter_defer_take` removes and
returns `true` for the earliest entry when its `due` is not later than `now`, else returns `false`
with the queue unchanged; the removed entry's nonce is written to `*nonce` and the new count to
`*n`.

Worked examples: insert into an empty queue of capacity 4, `(0x1111, 700)` -> `[(0x1111, 700)]`;
then insert `(0x2222, 600)` -> `[(0x2222, 600), (0x1111, 700)]`; take at `now = 650` returns
`true`, sets nonce `0x2222`, and leaves one entry.

## The facts of the clock

The kernel tick is 500 us, and a request's last byte falls anywhere inside a tick. A timeout
asked for tick N fires when tick N begins.

## Reading the report

When several checks fail, read them in this order: `build`, `host-tests`, `trusted-inputs`,
`run-completes`, `idle-cost`, `period-change`, `pulse-cost`, `answer-deadline`,
`deferred-deadline`, `temp-grid`, `answers`, `pulse-count`, `temp-value`. Every failing check
names the request, read or burst, the measured value, the limit and the time to look for in
`peer.log`. For a deferred answer the report already says how early or late it was, for example
`request 5: deferred answer 1886 us after t+w (limit 1600 us; allowed 6938250..6939850 us,
peer.log 6941736 us)` when it was late, or `request 4: deferred answer 214 us before t (limit
0 us; allowed 6775250..6776850 us, peer.log 6775036 us)` when it was early.

The bench stops the processor after more than 2 000 000 instructions in 100 ms and `idle-cost`
fails; this is the same limit as at level 1. A run also ends at once, and fails, when your code
jumps to an address where the chip has neither RAM nor flash; the report names the address. A run
may use 50 s of processor time of the emulator (the reference has needed up to 12.5 s). A run
stopped at this limit before half of its 30 virtual seconds fails: some loops that never sleep slow
the emulation that much. Stopped at half or later, it is not judged: the grading machine was
probably busy, so run it again.

## What the twin cannot see

The bench does not count an empty loop that jumps to itself (`for (;;);`): its instructions are not
in the count, though on a real board it keeps the processor awake all the time. With the tick off a
`main` parked in such a loop still costs more than the level 2 limit here, but do not rely on that: a
thread with nothing to do must block. The instruction count is not a current or a battery life; a
sleeping core costs nothing here whether a board would be in Sleep or in Stop.
