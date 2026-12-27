# QuietTick, level 2: deeper sleep, cheap bursts, a new period

You have solved level 1, or you are given a solution of it: the `firmware/` you start from is
correct for level 1. The same logger now has to last much longer on its battery, and the
concentrator may change the measurement period while the device runs. The frames, the given
functions, the grid, the run, `peer.log` and `renode/README.md` are as at level 1.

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
4. Requests during a burst and in the middle of a quiet stretch of several seconds are still answered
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

## Reading the report

When several checks fail, read them in this order: `build`, `host-tests`, `run-completes`,
`idle-cost`, `period-change`, `pulse-cost`, then the rest. Every failing check names the request,
read or burst, the measured value, the limit and the time to look for in `peer.log`.

The simulation has a processor budget: a firmware that never sleeps makes it so slow that it is
stopped, and `run-completes` fails.

## What the twin cannot see

The bench does not count an empty loop that jumps to itself (`for (;;);`): its instructions are not
in the count, though on a real board it keeps the processor awake all the time. With the tick off a
`main` parked in such a loop still costs more than the level 2 limit here, but do not rely on that: a
thread with nothing to do must block. The instruction count is not a current or a battery life; a
sleeping core costs nothing here whether a board would be in Sleep or in Stop.
