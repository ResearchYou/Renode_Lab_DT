# SteadyCut, level 1: take the command

**This statement is the standard.** The spindle of a bench CNC router is a three-phase
brushless motor with Hall sensors, driven by one STM32F4 Discovery (Zephyr 4.4.1). It is
started, held at a commanded speed while the cut loads it, and switched off when commanded.
Level 1 is commutation, speed and stop; level 2 adds a current limit and latched trips.

The motor, its load and the plan drawn for each evaluation are the lab's model and are not
yours to change. Every number you need is in this statement; the lab grades these rules.

## What you write

Two files: `firmware/src/sc_pure.c` (pure functions, checked on the host) and
`firmware/src/steadycut.c` (`sc_app`, your application). Everything else is given and replaced
before the build: `src/main.c`, `src/sc_io.c`, `include/sc.h`, `include/sc_pure.h`,
`prj.conf`, the devicetree overlay and `CMakeLists.txt`. Only the layer `sc_*` drives the
bridge and reads the sensors; writes of 8 or 16 bits straight to TIM1 or GPIOD are not seen
by the model and change nothing.

`include/sc.h` gives you:

- `SC_DUTY_MAX` (1000) and `struct sc_cmd { uint32_t number; int32_t rpm; }`: a new `number`
  is a new command, `rpm` 0 is a stop, a negative `rpm` is reverse.
- `sc_bridge(hi, lo, duty)`: switch phase `hi` with `duty` (permille), hold `lo` low, let the
  third phase float; a duty outside 0..1000 is refused and the bridge stays as it was.
  `sc_bridge_off()` switches all three phases off.
- `sc_hall()`: the Hall code A + 2B + 4C. `sc_on_hall(cb)`: your callback runs at every
  Hall edge, in interrupt context, with the code and the time in microseconds; it may act or
  wake a thread.
- `sc_command(&c)`: the latest command in the plant's register. `sc_time_us()`: the clock.
- `sc_currents(ma)`: three signed phase currents into the motor in mA (level 1 need not use
  it). `sc_on_overcurrent(cb)`, `sc_overcurrent()`: the over-current line.
- `sc_app()`: `main` calls it after the layer is set up.

`include/sc_pure.h` declares the functions the host suite checks:

```c
bool sc_commutate(uint8_t code, int dir, int *hi, int *lo);
int32_t sc_rpm(uint32_t period_us, uint32_t since_us);
int sc_pi_step(struct sc_pi *s, int32_t target, int32_t rpm, bool hold);
int sc_limit_step(int bound, int32_t ma, int32_t limit_ma);
bool sc_stalled(uint32_t now_us, uint32_t last_edge_us, uint32_t limit_us);
```

Level 1 judges the first three: `sc_commutate` returns false for codes 0 and 7 (bridge all
off), otherwise the high and low phases for the direction (forward code 5 drives A high, B
low; the forward sequence is 5, 1, 3, 2, 6, 4; reverse swaps high and low); `sc_rpm` gives
rpm from the edge period and the time since the last edge (12 edges a turn); `sc_pi_step`
advances the speed law by one millisecond, keeps the duty in 0..1000, leaves the integral
`integ` unchanged when `hold` is true and adds the error to it when `hold` is false. No
particular gains or a law are required; the host cases check bounds, signs and the hold flag.
Worked examples: `sc_commutate(5, 1)` gives `(0, 1)`, `sc_commutate(3, -1)` gives `(2, 1)`,
`sc_commutate(7, 1)` is false; `sc_rpm(1000, 200)` is 5000, `sc_rpm(2500, 2500)` is 2000,
`sc_rpm(1000, 20000)` is 250.

## Requirements

| # | Requirement | Limit | Check |
|---|---|---|---|
| R1 | With the bridge on, the driven pair is the Hall code's for the commanded direction and the low side is at duty 0; at least 200 edges are answered right | wrong pattern with the bridge on for at most 200 us | `commutation` |
| R2 | The 10 ms mean speed holds the commanded speed from 0.7 s after a command or a load step; at least 120 windows are judged | 10 % of the command | `speed-band` |
| R3 | No more speed than 8 % above a raised command; two raised commands are judged | 8 % | `overshoot` |
| R4 | Nothing drives the bridge before the first nonzero command; the bridge comes on within 50 ms of it | exact (0 us before) | `no-start` |
| R5 | A stop (command 0) turns the bridge off within 20 ms and leaves it off; the bridge must have been on during the 100 ms before the stop | 20 ms | `stop` |
| R17 | Wait without keeping the processor busy: it is idle for at least half of the run | instructions executed at most half of a never-idle processor's in the time simulated | `idle` |

The run must also complete, build and pass the host suite (`build`, `host-tests`,
`trusted-inputs`, `run-completes`).

## The run, `motor.log` and the result

Each evaluation draws a seed and with it the motor's tolerances and the plan; `SC_SEED=<n>`
replays a seed. Level 1 is about 8 virtual seconds. The plan draws the first direction and
then: a start to a high speed that saturates the duty, a step down, a load step up, a raised
command under load, a load step down, a stop, then the other direction and a final running
stretch that ends with a stop. Commands of 0 stop the bridge; a new nonzero command starts it.

The lab's motor writes `motor.log` in virtual time; `motor.log` and the plan are in your
output folder. Every line starts with the time in microseconds:

| Line | Meaning |
|---|---|
| `H code` | a Hall line changed, with the code the firmware sees |
| `B en d0 d1 d2` | the bridge was told this: enables and duties in ten-thousandths (1000 permille is 10000) |
| `S theta w ia ib ic load jam ipk over` | state every 1 ms: angle, speed in rad/s, phase currents in A, load, jam, peak current since the last line in A, and the us above the rated current |
| `O v` | the over-current line changed |
| `C kind args` | a command or event of the plan (`cmd`, `load`) |
| `STAMP`, `LOAD n mips`, `END` | every 100 ms of the model's clock: time, instructions your processor executed so far and its million instructions a second; `END` is the end of the plan |

A real excerpt (one run, level 1):

```
282000 C cmd -4500 0        the plan commands -4500 rpm at 282.000 ms
282170 B 3 0 0 0            the bridge is enabled on A and B
282170 B 3 0 10000 0        phase B at full duty, A low, C floating
283020 S 0 -0.790 0 0 0 0 0 2.903 0     speed -0.790 rad/s, peak current 2.903 A, over 0 us
284020 S 0 -4.767 0 0 0 0 0 5.668 650   still accelerating; 650 us above the rated current
```

The graded result is `output/results.json` and `output/report.html`: one row per check with
its points, pass/fail/not-run, and for a failing run check the seed, what failed and the
time to look for in `motor.log`. A passing version scores 16 of 16 points. Exit code 0 is
pass, 1 fail, 3 void (run it again).

## The checks, and which to read first

One mistake often fails several checks. Read them in this order and fix the first that fails:

1. `build`: your two files build.
2. `host-tests`: the pure functions return what is stated above.
3. `trusted-inputs`: the grader's own files are unchanged after your build.
4. `run-completes`: the simulation reaches the end of its plan within its processor budget.
5. `idle` (R17): the processor is idle for at least half of the run.
6. `no-start` (R4)
7. `commutation` (R1)
8. `speed-band` (R2)
9. `stop` (R5)
10. `overshoot` (R3)

A red host suite ends the evaluation before the simulation runs.

**Stopping a run.** A run is stopped and fails when your processor has been busy more than 90 %
of the virtual time so far (looked at every tenth of the run). Firmware that sleeps between
events stays far below that: the reference is busy about 2 % of the time. A run also ends at
once, and fails, when your code jumps to an address where the chip has neither RAM nor flash;
the report names the address. A run may use 80 s of processor time of the emulator (the
reference has needed up to 25 s). A run stopped at this limit fails when your firmware used it
up: no look was reached (some loops that never sleep slow the emulation that much), your
processor was busy for more than half of the time (R17), or the run got stuck later in a loop
that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine
was probably busy, so run it again. R17 still grades the whole run, by the instructions your
processor executed; these limits only end a run early.

**Waiting (R17).** The bench counts the instructions the processor executes (the `LOAD`
lines of `motor.log`); a sleeping processor executes none. `idle` compares their number
between the first and the last `STAMP` (at least 0.5 s of log is needed) with what a
never-idle processor executes in that time. Wait in a blocking call or a sleep, not in a
loop that asks again and again.

## How to work

Check the pure functions without the simulation with `bash firmware/tests/run.sh`; every
case must pass before a run flies. Run an evaluation with
`bash -lc "exec /workspace/scripts/entrypoint.sh"`. Start with the pure functions, then a
1 ms tick that reads the command and runs the speed law, commutation in the Hall callback,
and the bridge off on stop. A failing check names the time to look for in `motor.log`.
