# SteadyCut, level 2: keep the drive safe

**This statement is the standard.** The spindle of a bench CNC router is a three-phase
brushless motor with Hall sensors on one STM32F4 Discovery (Zephyr 4.4.1): started, held at a
commanded speed under load, never above its rated phase current, and off for good on a jam or
a Hall fault. Level 2 adds the current limit of both signs, the trips and the restart; you
start from a correct level 1 solution and with the two new stubs it fails the new checks.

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
- `sc_hall()`: the Hall code A + 2B + 4C. `sc_on_hall(cb)`: your callback runs at every Hall
  edge, in interrupt context, with the code and the time in microseconds; it may act or wake
  a thread.
- `sc_command(&c)`: the latest command in the plant's register. `sc_time_us()`: the clock.
- `sc_currents(ma)`: three signed phase currents into the motor in mA, as of now.
  `sc_on_overcurrent(cb)`, `sc_overcurrent()`: the over-current line, which rises above the
  rated current of 4.0 A and falls back below it.
- `sc_app()`: `main` calls it after the layer is set up.

`include/sc_pure.h` declares the functions the host suite checks:

```c
bool sc_commutate(uint8_t code, int dir, int *hi, int *lo);
int32_t sc_rpm(uint32_t period_us, uint32_t since_us);
int sc_pi_step(struct sc_pi *s, int32_t target, int32_t rpm, bool hold);
int sc_limit_step(int bound, int32_t ma, int32_t limit_ma);
bool sc_stalled(uint32_t now_us, uint32_t last_edge_us, uint32_t limit_us);
```

`sc_commutate` returns false for codes 0 and 7 (bridge all off), otherwise the high and low phases for the direction (forward code 5 drives A high, B low; the forward sequence is 5, 1, 3, 2, 6, 4; reverse swaps high and low). `sc_rpm` gives rpm from the edge period and the time since the last edge (12 edges a turn). `sc_pi_step` advances the speed law by one millisecond, keeps the duty in 0..1000, leaves `integ` unchanged when `hold` is true and adds the error to it when `hold` is false. `sc_limit_step(bound, ma, limit_ma)` returns the next bound in 0..1000: it moves up when the current is below a positive limit, down when above it, and with a negative `limit_ma` it is a floor (moves up when the current is below the floor, down when above). `sc_stalled(now_us, last_edge_us, limit_us)` says whether no edge has come for longer than `limit_us`. No particular gains or law are required; the host cases check bounds, signs, the hold flag and the stall predicate. Worked examples: `sc_commutate(5, 1)` gives `(0, 1)`, `sc_commutate(3, -1)` gives `(2, 1)`, `sc_commutate(7, 1)` is false; `sc_rpm(1000, 200)` is 5000, `sc_rpm(2500, 2500)` is 2000, `sc_rpm(1000, 20000)` is 250; `sc_stalled(100000, 30000, 60000)` is true, `sc_stalled(100000, 50000, 60000)` is false, `sc_stalled(100000, 100005, 60000)` is false.

## The clock in two contexts

The Hall handler and the periodic tick read the clock in two contexts. The tick can read the clock a little before the Hall handler stamps an edge, so two readings can arrive out of order by a microsecond. A difference of unsigned times must be read with that in mind: the later-read edge time can be greater than the earlier-read now.

## Requirements

R1 to R5 are level 1's; every one still counts.

| # | Requirement | Limit | Check |
|---|---|---|---|
| R1 | With the bridge on, the driven pair is the Hall code's for the commanded direction and the low side is at duty 0; at least 200 edges are answered right | wrong pattern with the bridge on for at most 200 us | `commutation` |
| R2 | The 10 ms mean speed holds the commanded speed from 0.7 s after a command or a load step; at least 120 windows are judged | 10 % of the command | `speed-band` |
| R3 | No more speed than 8 % above a raised command; two raised commands are judged | 8 % | `overshoot` |
| R4 | Nothing drives the bridge before the first nonzero command; the bridge comes on within 50 ms of it | exact (0 us before) | `no-start` |
| R5 | A stop (command 0) turns the bridge off within 20 ms and leaves it off; the bridge must have been on during the 100 ms before the stop | 20 ms | `stop` |
| R6 | No phase current above 9.0 A at any instant; judged after the motor reaches half of the first command | 9.0 A | `peak-current` |
| R7 | Above the rated 4.0 A for at most 20 ms in any 100 ms; judged after the motor reaches half of the first command | 20 ms | `over-current-time` |
| R8 | A jammed tool: the bridge is off for good until the next command, within 150 ms of the jam; the motor must be turning at half the command 1 ms before the jam | 150 ms | `stall-trip` |
| R9 | An invalid Hall code lasting 100 us: the bridge is off for good until the next command within 5 ms of the first invalid code; the motor must be turning at half the command 1 ms before the fault | 5 ms | `hall-trip` |
| R10 | A nonzero command after a trip turns the bridge on within 50 ms; the bridge must have been off 1 ms before the command | 50 ms | `restart` |
| R17 | Wait without keeping the processor busy: it is idle for at least half of the run | instructions executed at most half of a never-idle processor's in the time simulated | `idle` |

The run must also complete, build and pass the host suite (`build`, `host-tests`, `trusted-inputs`, `run-completes`).

## The run, `motor.log` and the result

Each evaluation draws a seed and with it the motor's tolerances and the plan; `SC_SEED=<n>`
replays a seed. Level 2 is about 11 virtual seconds. The plan draws the first direction and
then: a heavy start and a load step down, a large commanded step down (braking current), a
load increase and a raised command at the current limit, a load step down, a jam at speed
released after 0.5 s, a restart command, a stop, the other direction and a load increase, a
Hall line stuck low or high for 0.5 s (an invalid code appears within an electrical turn), a
restart command, and a final running stretch that ends with a stop.

The lab's motor writes `motor.log` in virtual time; `motor.log` and the plan are in your
output folder. Every line starts with the time in microseconds:

| Line | Meaning |
|---|---|
| `H code` | a Hall line changed, with the code the firmware sees (faults included) |
| `B en d0 d1 d2` | the bridge was told this: enables and duties in ten-thousandths (1000 permille is 10000) |
| `S theta w ia ib ic load jam ipk over` | state every 1 ms: angle, speed in rad/s, phase currents in A, load, jam, peak current since the last line in A, and the us above the rated current |
| `O v` | the over-current line changed |
| `C kind args` | a command or event of the plan (`cmd`, `load`, `jam`, `release`, `hall`) |
| `STAMP`, `LOAD n mips`, `END` | every 100 ms of the model's clock: time, instructions your processor executed so far and its million instructions a second; `END` is the end of the plan |

A real excerpt (one run, level 2):

```
4829000 C jam 0 0                        the plan jams the tool at 4829.000 ms
4829000 S 0 -440.117 0 0 0 0 0 1.251 0   still turning at -440 rad/s, peak 1.251 A
4889821 B 0 0 0 0                        the bridge off about 60.8 ms after the jam
9021586 H 7                              the Hall code becomes 7 (an invalid code)
9021591 B 0 0 0 0                        the bridge off 5 us after the invalid code
```

The graded result is `output/results.json` and `output/report.html`: one row per check with its points, pass/fail/not-run, and for a failing run check the seed, what failed and the time to look for in `motor.log`. A passing version scores 30 of 30 points. Exit code 0 is pass, 1 fail, 3 void (run it again).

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
10. `stall-trip` (R8)
11. `hall-trip` (R9)
12. `restart` (R10)
13. `peak-current` (R6)
14. `over-current-time` (R7)
15. `overshoot` (R3)

When `speed-band` and `restart` are red together, read `restart` first: a drive that never
comes back after a trip also holds no speed. A red host suite ends the evaluation before
the simulation runs.

**Stopping a run.** A run is stopped and fails when your processor has been busy more than 90 %
of the virtual time so far (looked at every tenth of the run). Firmware that sleeps between
events stays far below that: the reference is busy about 2 % of the time. A run also ends at
once, and fails, when your code jumps to an address where the chip has neither RAM nor flash;
the report names the address. A run may use 180 s of processor time of the emulator (the
reference has needed up to 32 s). A run stopped at this limit fails when your firmware used it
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

Check the pure functions without the simulation with `SC_LEVEL=2 bash firmware/tests/run.sh`
(plain `bash firmware/tests/run.sh` checks level 1's cases); every case must pass before a
run flies. Run an evaluation with `bash -lc "exec /workspace/scripts/entrypoint.sh"`. Start
with the limiter and the stall predicate in `sc_pure.c`, then the current look against both
signs, the two trips, the latch and the restart. A failing check names the time to look for
in `motor.log`.
