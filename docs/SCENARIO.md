# UnderDeck: altitude hold for a bridge-inspection quadcopter (scenario design)

Branch `stm32f4/quad-altitude-hold`, image tag `stm32f4-quad-altitude-hold`. Teaching notes, the
evidence table and the origin of the limits are in [INSTRUCTOR.md](INSTRUCTOR.md); the checks are stated
once, in [the statement](statement/problem.md.in); their code is
[validate.py](../trusted/tools/validate.py).

## 1. Story and teaching goals

The Anghel Saligny bridge carries the railway over the Danube at Cernavodă. A small quadcopter inspects
its steel deck from below, where there is no GPS, and drops a floating water-quality sensor into the
river. Trains push gusts of air down from the deck. The participant writes one of three
modules, by level: the controller, the barometer health and landing logic, or the altitude estimate.
The learning goals per level are in [scenario.yaml](../scenario.yaml).

## 2. Topology

One Renode machine (`stm32f4_discovery-kit.repl`), Zephyr 4.4.1, board `stm32f4_disco`.

| Part | What | Trusted |
|---|---|---|
| `fusion.c`, `control.c`, `health.c` | the participant's copies, also of the two given ones | no |
| `hub.c`, `motors.c`, headers, `CMakeLists.txt`, `prj.conf` | the image's copies in `trusted/firmware` | yes |
| `sysbus.hub` | `QuadPlant.cs` at `0x50000000`: registers, data-ready IRQ, 1 kHz vertical physics, flight script, `plant.csv`, `events.log` | yes |
| USART2 | debug output (`uart.txt`), shown and never judged | no |

The IRQ is NVIC line 62, level triggered, once per accelerometer sample (500 Hz), dropped by reading `STATUS`.

## 3. One evaluation

[evaluate.py](../trusted/tools/evaluate.py) follows the order of the kit's `SANDBOX.md`:

1. Hash the trusted files. Copy the three modules (plain files up to 1 MiB, no links) into the grader's application.
2. Build with `west`, then compile and run the host suite ([suite.py](../trusted/native/suite.py), 50 checks at levels 1 and 3, 52 at level 2), all as another user who cannot read `trusted/`. The suite's process returns raw values; the comparison happens outside.
3. Kill everything of that user, compare the hashes. A red build or suite ends the run here.
4. Only now draw the seed, or take `QUAD_SEED`. The second flight has the next seed with the other fault kind (`seed_pair.py`).
5. Fly both seeds in Renode, 60 s each (three at level 2), in ten 6 s slices, with a 120 s processor budget and a reset macro (`macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"`, right after `LoadELF`); judge how each run ended, then the flights. The plant's clock and logs carry on through a reset; the flight is still judged.

The image is built with `--build-arg QUAD_LEVEL=1|2|3` (default 1) on a base image with labkit 1.15.0 or later.
`QUAD_FLY_ANYWAY=1` flies although the suite is red; only a matrix pack sets it, and the report says so. Renode runs ahead of real time:
the logs of seed 17 were the same byte for byte with and without. `QUAD_ADVANCE_IMMEDIATELY=0` holds it back.

## 4. Plant and sensor model (trusted)

Vertical axis only; the attitude loop is a black box that keeps the drone level. Integrated
at 1 kHz virtual time:

- Mass 1.40 kg with the buoy, 1.15 kg after the drop, both scaled by a per-run vehicle
  mass factor drawn ±8 % (`mass_kg` logged, and `drop_mass_kg` varies ±0.03 kg before the
  scale); g = 9.81 m/s^2.
- Motor throttle `u = (pulse - 1000) / 1000` clamped to [0, 1], first-order lag with 40 ms
  time constant; static thrust `T = 8.0 N * (0.3 u + 0.7 u^2) * (V / 16.8)^2`.
- Battery `V = V0 - 0.012 V/s * t_armed`, with `V0` drawn uniformly from 14.4 to 14.8 V
  per run (4S pack not always full; thrust scales as `(V / 16.8)^2`).
- Air drag `-0.25 * v_rel * |v_rel|` N with `v_rel = v - w`.
- Ground at z = 0: no penetration; touchdown speed recorded.
- Hover throttle is about 0.60 with the buoy and 0.53 without at 16.8 V, and higher from
  a lower starting voltage (about 0.72 and 0.64 at 14.4 V).
- `ACC_Z` = `(F_thrust + F_drag + F_ground) / m` + bias + noise (sigma 0.15 m/s^2), bias
  uniform in [-0.30, 0.30] m/s^2 per run.
- `BARO_P` = `p0 - 11.9 Pa/m * (z(t - 20 ms) + drift(t))` + noise (sigma 4 Pa, about
  0.34 m); `p0` uniform in [99000, 103000] Pa per run; 50 Hz. `drift(t)` ramps linearly
  from 0 at 32 s to a drawn value in [-0.4, 0] m at 60 s (slow low drift near the ground).
- `RANGE_MM` = z + noise (sigma 10 mm), 25 Hz, valid 50 to 4000 mm, `0xFFFFFFFF`
  otherwise.

Flight script: 0 to 1 s calibrate disarmed; 1.0 s ARM and set point 1.5 m; 8.0 s set point 6.0 m; 14.0
to 17.0 s downdraft of 3.0 m/s (±20 % per run); 20.0 s buoy release (1.40 to 1.15 kg, ±0.03 kg); 26.0
to 27.5 s brownout with thrust capped at 30 %; 36.0 s set point 2.0 m; landed by 60.0 s.

Barometer events, drawn per flight from a generator of their own so that the noise stream of a seed
stays the same:

| Event | Stuck flight | Missing flight | Jump flight (level 2 only) |
|---|---|---|---|
| Fault | value repeats from 30.5 to 52 s on, 1.5 to 3 m off, `BARO_SEQ` counts on | `BARO_SEQ` stands still from 32 to 52 s on | the reading is 1.25 to 1.75 m too high or too low from 30.5 to 52 s on, sign drawn; 50 new values a second with fresh noise |
| Harmless: one value for 3 more samples | 10.5 to 11.5 s | 10.5 to 11.5 s | 10.5 to 11.5 s |
| Harmless: 22 samples missing, 0.46 s | 22.5 to 23.5 s | 22.5 to 23.5 s | 22.5 to 23.5 s |

From 30 s to the fault every flight has a slow barometer: first 0.46 s of silence, which is in every draw because no fault comes before 30.5 s, then bursts of 1 to 4 values, each value four times,
and 0.46 s between two bursts, all drawn. So harmless repeats and pauses are everywhere the fault can be, and a
firmware that acts on the clock, or on one look at the sensor, is wrong ([redteam](../redteam/README.md)). The
faults cannot come before 30.5 s (the drone is still climbing out of the brownout) or after 52 s (8 s from 2 m
is what the landing needs with a margin). Above 4 m the stuck flight has no altitude sensor: over 6 s
the accelerometer drifts about 0.13 m (1 sigma), so only the descent speed is checked there.

## 5. Tools beside the image

- `trusted/hostfly`: the plant and the whole firmware as a native program, a few seconds per flight. Used for tests, predictions and margins. It has no timing. `-D__arm__` builds what a tree keeps for the target.
- `mutants.py`: the mutation set, its predictions, and the pack for a matrix run with `lab batch`.
- `margins.py`: the reference's distance from every limit, into `margins.json`.
- `docs/tools/render_statement.py`: the statements of the three levels from one template.

## 6. Tests

`python3 -m pytest trusted/tools/tests` with labkit on `PYTHONPATH`. They need gcc, and a user namespace
for the sandboxed evaluation (skipped without). `west` and Renode are replaced by native builds
there, so the Zephyr build, the C# plant and all timing are only tested by a run of the image.

## 7. Known limits

- The plant has one vertical axis and a black-box attitude loop.
- The given modules of a level are readable source: the answers of the other two levels.
- Fault times can be guessed: 1 % of evaluations at most, for a guesser of one or both faults ([redteam](../redteam/README.md)).
- Renode counts instructions, not flash wait states, so `loop-timing` is kinder than hardware.
