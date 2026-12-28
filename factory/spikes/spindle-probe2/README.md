# SteadyCut probes (mt02): cost, the I/O layer, fresh seeds

Zephyr 4.4.1, `stm32f4_disco`, Renode 1.16.1. Copies of the spike's model with an over-current line
on PB8, a stuck Hall line, `STAMP` lines and a rated current from the plan
([MotorPlant.cs](MotorPlant.cs)); a probe firmware on the harness's I/O layer
([fw/include/sc.h](fw/include/sc.h), [fw/src/sc_io.c](fw/src/sc_io.c), [fw/src/main.c](fw/src/main.c)).
Outputs under `~/lab-runs/mt02/`. Prediction: [PREDICTION.md](PREDICTION.md), commit `bc0d3bba`,
28 Dec 07:06:34, before the first pod. P3's limits: [P3-LIMITS.md](P3-LIMITS.md), commit
`98bce7e6`, 07:30:57, before its flight.

## P1. Cost (5 virtual s, one seed, processor = user + sys of Renode; `mt02-cost1`)

| Row | Current looked at | step us | L mH | processor s | wall s | quoted line |
|---|---|---|---|---|---|---|
| start-up only (10 ms) | - | 10 | 1 | 5.9 | 4.0 | `== boot:... wall=3.96s user=5.41s sys=0.53s` |
| asleep, bridge off | never | 10 | 1 | 14.7 | 9.1 | `== floor:... user=13.09s sys=1.57s` |
| asleep | never | 20 | 1 | 13.3 | 9.0 | `== floor20:... user=11.71s sys=1.59s` |
| asleep | never | 50 | 1 | 12.5 | 8.9 | `== floor50:... user=10.91s sys=1.55s` |
| running | 5000 /s | 10 | 1 | 63.0 | 33.5 | `== r5k:... user=57.26s sys=5.77s` |
| running | 2000 /s | 10 | 1 | 36.5 | 19.7 | `== r2k:... user=33.13s sys=3.42s` |
| running | 1000 /s | 10 | 1 | 28.7 | 15.7 | `== r1k:... user=25.95s sys=2.76s` |
| running | 1000 /s | 20 | 1 | 24.8 | 13.5 | `== r1ks20:...` |
| running | 1000 /s | 20 | 3 | 26.9 | 14.8 | `== r1kL3:... user=24.21s sys=2.66s` |
| running | on the line, speed law 1 kHz | 20 | 3 | 25.0 | 13.6 | `== comp1k:...` |
| running | on the line, speed law 200 Hz | 20 | 3 | 19.0 | 10.7 | `== comp200:... user=17.05s sys=1.94s` |
| running | 1000 /s, speed law 200 Hz | 20 | 3 | 26.6 | 14.7 | `== r1ks200:...` |
| never sleeps (0.5 virtual s, `mt02-spin2`) | - | 20 | 3 | 45.0 | 24.1 | `== spinA:... user=41.19s sys=3.81s`, `reads=478208` |

Where the cost is: the firmware's periodic work (timer interrupt, thread switch, register reads,
PWM writes): about 9.7 processor s a virtual second at 5 kHz, 4.4 at 2 kHz, 2.8 at 1 kHz above the
sleeping floor. The model's own steps are the floor's share (10 us: 1.8 a virtual second). A firmware
that never sleeps costs about 78 a virtual second. The 5 s never-sleeping row of `mt02-cost1` killed
its pod (`error:OOMKilled`, 3 GiB); its other rows had printed, its output directory was lost.

**Goal reached.** The level 2 probe reference (a look at 1 kHz, L 3 mH, step 20 us, 11 virtual s)
costs **37.4 to 38.3 processor s** and 19.8 to 20.3 wall s on 10 seeds (`mt02-p3a`), against the
goal of 60 and the spike's 80 to 137 for 13 s. A limiter that looks every 200 us costs 101 to 107:
over the goal, legal, and inside a budget of 3 x 38.

What each change costs in realism: L from 1 mH to 3 mH (a slow winding; real spindle motors of this
size are limited in hardware at tens of kHz) and R 1.0 to 0.7 ohm; the over-current line is how real
drivers report it, but it is not needed for the cost once the look is 1 kHz; step 20 us moves a
Hall edge by up to 20 us, 8 % of the 260 us quarter sector.

## P2. The I/O layer (`mt02-lat1`, 2000 edges at 4000 rpm, `analyze.py`)

| Design | least / median / most, us | two runs |
|---|---|---|
| commutation in the callback | 3 / 5 / 11 | md5 `32b6903a6be2` = `32b6903a6be2` |
| in a thread the callback wakes | 3 / 9 / 16 | md5 `49adf5ac2d43` = `49adf5ac2d43` |
| callback, step 10 us, L 1 mH | 5 / 5 / 15 | one run |

`cb1.log: n=2000 least=3 median=5 most=11 us, edges without a pattern=0`. The spike's direct
register use gave 3 / 4 / 14.

## P3. Fresh seeds 11 to 20 (level 2 plans of `motor.py`; `mt02-p3a`, `mt02-p3b`, `p3judge.py`)

Worst value over the 10 seeds; margin against the limit.

| Limiter or law | pass | speed % (10) | overshoot % (8) | peak A (9) | above 4 A, ms (20) | stall trip ms (150) | Hall trip us (5000) | wrong pattern us (200) |
|---|---|---|---|---|---|---|---|---|
| duty bound, look at 1 kHz (reference) | 10/10 | 0.28 | 0.22 | 6.53 (27 %) | 12.6 (37 %) | 60.4 | 2 | 25 |
| off until the next look, 200 us | 10/10 | 0.48 | 0.33 | 4.22 | 1.6 | 60.5 | 2 | 25 |
| over-current line, bound lowered at each cut | 10/10 | 3.9 | 0.23 | 4.05 | 0.6 | 60.4 | 2 | 25 |
| off until the next look, 1 ms | 0/10 | 100 | 23.3 | 5.97 | 20.5 | | | |
| bang-bang speed law, duty bound | 0/10 | 14.6 | 7.0 | 8.57 (5 %) | 34.4 | 60.4 | 2 | 25 |

The reference's seed 11 flown twice is byte-equal (`3d31c23dc67c` = `3d31c23dc67c`). Restart: 1 ms
at most (limit 50 ms). Stop: 0.9 ms (20 ms).

**The first judgment failed the reference on seed 15** (`hall-trip worst=8782`): the stuck line made
code 7 for no time at all (`9231000 H 7`, `9231000 H 3`), which no firmware can read. The validator
now counts an invalid code that lasts 100 us; no limit moved. Step 1's model should apply a Hall
fault so that no code of zero width is written.

## Differences from the prediction

- P1: the floor is 13 to 15 processor s, not 20 to 35. A 20 us step saves 16 % of the model's share,
  not a third. A speed law at 200 Hz saves 24 % on the line design (predicted under 20 %), 1 % with
  periodic looks. Never sleeping costs 78 a virtual second (predicted over 10).
- P2: as predicted (11 and 16 us under 30 and 60).
- P3: the reference passed on 9 of 10 as first judged (the validator's defect above), 10 of 10 after.
  Off-until-the-next-look does not have the smallest speed margin at 200 us; at 1 ms it fails
  everything. Bang-bang fails the speed band, as predicted.
- At most two pods was broken once for about 30 s: `mt02-spin` (a row whose plan kind did not exist
  yet, void) was started beside `mt02-p3a` and `mt02-p3b`.

Pods: `mt02-cost1`, `mt02-lat1`, `mt02-spin` (void), `mt02-p3a`, `mt02-p3b`, `mt02-spin2`.

Open: the limits' margins on the twin are 10 seeds; the peak margin of the reference is 27 %, the
closest to the floor of 25 %.
