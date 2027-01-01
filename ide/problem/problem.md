# UndaVerde, level 1: one intersection's signal plan

A boulevard with four intersections is to get a green wave. Each cabinet holds one STM32F4
controller and one signal head: three lamps for the main street (MAIN), three for the side
street (CROSS), two for the pedestrian crossing over the main street (PED) and a pedestrian
push button. All four controllers run the same program. Before they can ride a wave, each one
must run its own intersection safely. That is level 1: your controller follows a local plan.
The corridor bus between the controllers is silent at this level.

Times here are **bench milliseconds** (ms of your controller's clock). The bench runs ten
times faster than the street: a 3 s yellow is 300 ms.

## 1. What you are given and what you write

You write three files in `firmware/src/`:

| File | What it holds |
|---|---|
| `seq.c` | `clearance_ms`, `seq_step`, `seq_aspects` |
| `plan.c` | `offset_for_travel`, `corridor_phase`, `slew_ppm` |
| `control.c` | `uv_control`, your control loop |

The grader takes **only these three files** and builds them with its own copies of every other
file (`main.c`, `rs485.c`, `include/`, `prj.conf`, the board overlay, `CMakeLists.txt`, the
tests). A change to a given file has no effect on the grade.

## 2. The interface

The declarations, with their comments, are in `include/corridor.h` and `include/cfg.h`. The header
serves all three levels. Level 1 does not use the phases `PH_PREEMPT_G` and `PH_WAIT_ALIGN`, nor
`preempt_group`: your loop hands `seq_aspects` a 0 there.

`main()` sets up the board, leaves all three red lamps lit, reads the configuration block and
the node number, and calls `uv_control(cfg)`, which must never return.

`cfg` holds: `node` (0..3), `width_mm` (the width of this crossing in street millimetres),
and the plan: `cycle_ms` (6000..10000), `main_ms` (MAIN green), `cross_ms` (CROSS green) and
`offset_ms[4]` (used at level 2). The cycle is
`main_ms + 300 + 100 + cross_ms + 300 + 100`. Every run draws new values.

| Helper | What it does |
|---|---|
| `uv_now_ms()` | milliseconds since boot, this controller's own clock |
| `uv_sleep_until_ms(t)` | sleeps until `uv_now_ms()` reaches `t` |
| `uv_lamps(mask)` | drives all eight lamps in one write; bits `LAMP_MAIN_R` ... `LAMP_PED_G` |
| `uv_button_get(&e)` | the next button edge the interrupt saw: `e.level` (1 = closed) and `e.t_ms`; returns 0 when there is none |
| `uv_fault_get`, `uv_bus_get`, `uv_bus_send` | used at level 2 |

The lamps are on PB0..PB7, the button on PC8, the node number on PC2 and PC3. USART2 carries
your `printk` lines. The system tick is 0.5 ms and is the harness's: do not change SysTick or
any other system timer.

## 3. The pure functions

They are tested on the grader's computer (`host-tests`), with inputs drawn for each run.

- `clearance_ms(width_mm)`: the time to cross `width_mm` of street at 1.2 m/s, in bench ms:
  `width_mm / 12`, rounded up. Example: 7200 mm take 6 s on the street, so 600 bench ms.
- `seq_step(ph, elapsed_ms, pending, p, width_mm, &next, &consume)`: the normal cycle
  `PH_G_MAIN, PH_Y_MAIN, PH_AR_MAIN, PH_G_CROSS, PH_Y_CROSS, PH_AR_CROSS`, then again. It
  returns 1 and sets `next` when the phase `ph` has lasted its time after `elapsed_ms`,
  otherwise 0. Green times come from the plan `p`; yellow is 300 and all red 100 (the host
  tests allow 15 and 10 ms). `consume` is 1 when this step takes one pending pedestrian
  request, otherwise 0: the step from `PH_AR_MAIN` to `PH_G_CROSS` with a request pending
  takes it.
- `seq_aspects(ph, ped_mode, flash_on, preempt_group, ped_clear_ms)`: the lamp mask of a phase.
  `ped_mode` is `PED_NONE`, `PED_WALK` or `PED_CLEAR`; it counts during `PH_G_CROSS`,
  `PH_Y_CROSS` and `PH_AR_CROSS`. In `PED_CLEAR` and in the flashing phases `PH_FLASH_START`
  and `PH_FAIL_FLASH`, `flash_on` says whether the flashing lamps are lit: both vehicle yellows, and
  nothing else, in both phases. `PH_ALLRED_START` is all red. No lamp depends on `ped_clear_ms`.
- `offset_for_travel(travel_ms, cycle_ms)`: the offset of an intersection `travel_ms` of
  driving after the first one: 2 ms before the travel time, modulo the cycle; 0 for 0. A travel
  of 1 ms gives `cycle_ms - 1` ms.
- `corridor_phase(corridor_ms, offset_ms, cycle_ms)`: the position in the cycle,
  0..cycle-1, where 0 is the start of MAIN green, which comes at `offset_ms`.
- `slew_ppm(phase_err_ms)`: a clock rate correction of -200 ppm per ms of phase error, held
  within +/-600 ppm.

## 4. The rules of the intersection

The grader watches the lamps of all four controllers for 60 s of emulated time. A rule holds
when it holds on **every** controller.

| Rule | Your controller must |
|---|---|
| R1 | Within 500 ms of boot, flash yellow: both vehicle yellows together, 50 ms lit and 50 ms dark, pedestrian lamps dark, for 1000..2500 ms. Then show all red (MAIN, CROSS and PED red) for 300..800 ms. Then give MAIN its first green. The bench allows 5 ms beyond either end of both ranges. |
| R2 | Never light two conflicting lamps, not even for an instant: no green or yellow of MAIN together with a green or yellow of CROSS, never green and yellow of one street together, and the PED green never with a MAIN green or yellow. The two yellows of the start-up flash are not a conflict. |
| R3 | Run MAIN green, MAIN yellow, all red, CROSS green, CROSS yellow, all red, and again. Yellow lasts 300 ms (+/-15), all red 100 ms (+/-10). |
| R4 | Keep every vehicle green for at least 1000 ms. The bench allows 5 ms less, for the crystal and the loop's millisecond. |
| R5 | Keep the plan's cycle, from one MAIN green start to the next, within 20 ms, and its MAIN green within 30 ms, for the whole run. MAIN green, both yellows, both all reds and CROSS green add up to `cycle_ms` exactly: there is no spare time in a cycle. |
| R6 | Give a pedestrian phase only when the button was pressed, exactly one for each press however the contact bounces, and begin it within one cycle of the press. A press during a walk or its clearance is a new request. Two presses before the same CROSS green are two requests and get two phases in that green, with PED red between them: at the next CROSS green the second press is more than one cycle old. The phase begins during CROSS green: PED red off, PED green steady for 300 ms (+/-15), then PED green flashing (dark first, 50 ms dark and 50 ms lit, red off) for `clearance_ms(width)` (+/-10), then PED red. It may run on through CROSS yellow and the all red after it, but must be over before MAIN turns green. Between two phases one millisecond of PED red is enough. |
| R7 | Show exactly one lamp of each of the three groups at every instant, except during the start-up flashing and in the dark halves of the pedestrian clearance (both pedestrian lamps are dark in a dark half). |

The button contact bounces for up to 20 ms when it closes and stays closed for 120 ms.

## 5. Checks and points

| Check | Judges | Points |
|---|---|---:|
| `build` | your three files build with the given files | 1 |
| `host-tests` | the pure functions (section 3); a red host suite ends the run here | 1 |
| `trusted-inputs` | your build and code did not change the grader's files | 1 |
| `startup-sequence` | R1 | 2 |
| `conflict-free` | R2, and a MAIN and a CROSS green on every controller | 3 |
| `phase-order` | R3 | 2 |
| `min-green` | R4 | 1 |
| `cycle-split` | R5 | 2 |
| `pedestrian` | R6 | 3 |
| `no-dark` | R7 | 1 |
| `run-completes` | the emulation reaches its end and the system tick is still the given one | 1 |

18 points. A failing check names the controller, what it measured and the limit.

## 6. How to run

- Quick check of a few worked examples of the pure functions, no simulation:
  `bash firmware/tests/run.sh`. Passing it is not the grade.
- **Run** in the panel builds your files and grades them: **one** run of 60 s of the four
  controllers with a new seed (widths, plans, button presses and each controller's crystal
  error). It takes about two minutes. `results.json` and `report.html` are in `output/`,
  the lamp, input and console logs in `output/run1/`. The log prints the seed.

A run is stopped and fails when a controller's processor has been busy more than 60 % of the
virtual time so far (looked at every tenth of the run). Firmware that sleeps between events stays
far below that: the reference is busy about 1 % of the time.
A run may use 230 s of processor time of the emulator (the reference has needed up to 152 s).
A run stopped at this limit fails when your firmware used it up: no look was reached (some loops that
never sleep slow the emulation that much), a controller's processor was found busy for more than half
of the time, or the run got stuck later in a loop that never sleeps, for example one of resets.
Otherwise it is not judged: the grading machine was probably busy, so run it again. If that happens
every time, your firmware keeps the processor busy somewhere.
A run also ends at once, and fails, when a controller's code jumps to an address where the chip has
neither RAM nor flash; the report names the address.

Each controller's crystal is up to 300 ppm fast or slow. Do not wait in a loop that polls the
clock without sleeping: the run is then stopped and fails. Sleep.

## 7. Where to start

The starter builds, leaves the lamps all red and prints one line. Write `clearance_ms` and
`seq_aspects` first and run the quick check. Then `seq_step`. Then make `uv_control` show the
start-up sequence, then the cycle, and only then the button.

## Glossary

- `AR`: all red (the names `PH_AR_MAIN` and `PH_AR_CROSS`).
- `consume`: in `seq_step`, the output that is 1 when the step takes one pending pedestrian request.
