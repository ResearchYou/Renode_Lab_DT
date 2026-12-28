# Spindle spike (mt01): can the lab's twin carry a Hall-commutated motor driver?

**Verdict: go.** Zephyr 4.4.1 on `stm32f4_disco`, Renode 1.16.1, one machine, one trusted C# model
([MotorPlant.cs](MotorPlant.cs), equations in [PLANT.md](PLANT.md)). The model is this lab's: its
constants are chosen, not measured.

Prediction: [PREDICTION.md](PREDICTION.md), commit `eaef1af7`, 06:22:32 on 28 Dec, before the first
pod (`mt01-q1`, about 06:24). Runs are under `~/lab-runs/mt01/<id>/output/output/`.

## Interface

| What | How |
|---|---|
| Bridge | TIM1 CH1..3 (PE9, PE11, PE13) through Zephyr's PWM API = duty of phase A, B, C; EN of the three half bridges = PD0, PD1, PD2. Both transistors of a leg on is impossible by the model's driver, so there is nothing to judge (no dead time on this twin) |
| Hall | PB5, PB6, PB7, both edges. Lines 5, 6, 7 are driven by no output of any port (ex01). TIM1's alternate function list also has PA7 on line 7: it must stay unused |
| Current, commands | registers of the model at `0x50000000`: `0x10..0x18` signed mA per phase, `0x04` command number, `0x08` target rpm |
| What the model reads | write hooks on TIM1 (CCR1..3, ARR, CCER, BDTR) and GPIOD (ODR, BSRR), 32-bit accesses; only the duty, never the carrier |

## Answers

| Q | Answer | Run | Quoted line |
|---|---|---|---|
| Q1 bridge | PWM API plus three GPIOs works. The model logs every change with its virtual time (1 us). 1000 pattern switches gave 1000 lines (plus 3 for the duties), 21 us apart; two runs byte-equal (md5 `144afcddec1f`) | `mt01-q1` | `118 B 3 2500 5000 7500`, `139 B 6 2500 5000 7500` |
| Q2 edges | Edge to new pattern: 3 / 4 / 14 us (least / median / most), no edge lost or doubled up to 80 000 rpm. Table below | `mt01-second` | `3002080 H 1`, `3002084 B 5 4111 0 0` |
| Q3 current | **An ADC model exists** (`Analog.STM32_ADC`), not in the board's platform file; one line adds it and Zephyr's `adc_read` reads fed values. A read takes 106 us of virtual time and 270 us of wall time. A register read of the model costs nothing that shows. Take the register | `mt01-adc2`, `mt01-adccost` | `ADC t=51 rc=0 v=2000 took_us=106`; `== LOOP=2 rc=0 wall=10.97s`, `== LOOP=3 rc=0 wall=17.72s` |
| Q4 cost, step | 10 us: costs 15 % more than 200 us; 200 us is wrong (speed 12 % off). Use 10 us, timer driven (table below). Same seed twice in one batch: byte-equal | `mt01-cost2` | `== h10a:... md5=05948a2a3e22`, `== h10b:... md5=05948a2a3e22` |
| Q5 whole run | The probe passes on 3 seeds, each twice with equal logs | `mt01-q5` | `== w1a ... md5=a50cdbe7f009`, `== w1b ... md5=a50cdbe7f009` |
| Q6 separation | All 8 wrong firmwares caught on both seeds (table below) | `mt01-q6`, `mt01-re` | `VERDICT fail stall-trip` (x6s1) |
| Q7 free design | 3 flown beside the probe, all pass after one repair of the variant | `mt01-q5`, `mt01-re2` | `VERDICT pass` (d1s1, d3s1, d2s1) |
| Q8 verdict | go | - | - |

## Q2: latency in microseconds, dyno mode (the model imposes the speed)

| rpm (edges/s) | edge interrupt: n, least / median / most | polling every 1 ms: n, least / median / most, sectors with no write |
|---|---|---|
| 1200 (240) | 2059, 3 / 4 / 10 | 2059, 3 / 503 / 1004, 0 |
| 6000 (1200) | 2136, 3 / 4 / 13 | 1769, 2 / 419 / 838, 367 |
| 10 000 (2000) | 2160, 3 / 4 / 14 | 1075, 0 / 273 / 499, 1084 |
| 80 000 (16 000) | 480, 3 / 4 / 10 | 30, 28 / 43 / 57, 449 |

- A quarter of a sixth of a turn (25 % margin) is `1.25 s / rpm`. With the most measured, 14 us,
  commutation on the edge is in time up to about 89 000 rpm (flown to 80 000, most 14 us at 40 000);
  the motor's no-load speed is 11 460 rpm. Polling every 1 ms is in time up to 1250 rpm.
- What polling loses on the whole run (seeds 1, 2): speed error 23 % and 33 %, peak current 8.0 and
  7.3 A against 4.9 and 4.6 A.
- Edge while the handler runs: with a 150 us handler (`SLOW_US=150`, row `latslow`) nothing is lost
  at 20 000 rpm (sector 250 us); at 40 000 (sector 125 us) 324 of 1439 sectors passed before their
  pattern came and the handler ran again for the latest state (most 129 us). The pending bit is
  kept; it is one bit. The firmware counted 9609 of 9624 edges in the fast run (the last millisecond
  is not reported) and 7224 with the slow handler.
- The 100 us default quantum does not show: one machine.

## Q4: 10 virtual seconds under the probe firmware (`mt01-cost2`)

| step | wall s | processor s | max RSS | speed against 10 us | peak current |
|---|---|---|---|---|---|
| 10 us | 42.1, 42.9 | 80.4, 81.4 | 1.17 GiB | - | 4.17 A |
| 50 us | 37.8 | 72.0 | 1.11 GiB | 0.17 % worst | 4.21 A |
| 200 us | 36.5 | 69.4 | 1.09 GiB | 13.5 % worst, mean 4398 against 4992 rpm | 4.27 A |

The plant is cheap; the firmware's 5 kHz current loop is the cost. Stepping on demand from register
accesses would save little and the Hall edges need a clock of their own: **timer driven, 10 us.** At
200 us the edges are late by up to 200 us and the measured speed is wrong. These rows flew with an
earlier limiter gain.

## Q5: rules, worst value of the probe on seeds 1 to 3 (`mt01-q5`)

`judge.py PLAN LOG` reads the plan and the plant's log only. A run is 13 virtual s: start, two more
targets, two load steps, a jam, its release, a restart command.

| Rule | Limit | Worst | Margin |
|---|---|---|---|
| no bridge write "on" before the first command | 0 | 0 | counted |
| speed within the band, 10 ms means, from 0.8 s after a command or load step | 5 % | 0.17 % | 97 % |
| overshoot after a raised target | 8 % | 0.35 % | 96 % |
| phase current peak | 7.0 A | 5.02 A | 28 % |
| time above 5 A in any 100 ms | 5000 us | 350 us | 93 % |
| jam until the bridge is off for good (until the restart command) | 150 ms | 50.0 ms | 67 % |
| restart command to bridge on | 50 ms | 0.9 ms | 98 % |
| longest pattern that is not the Hall code's, bridge on | 125 us | 14 us | 89 % |

**The overshoot rule and the 7.0 A were set after flights were read** (the first limit was 6.0 A,
margin 16 %; without the overshoot rule the missing anti-windup passed). The next build step has to
confirm them on fresh seeds.

| seed | log md5 of both runs | verdict |
|---|---|---|
| 1 | `a50cdbe7f009`, `a50cdbe7f009` | pass |
| 2 | `460165f46074`, `460165f46074` | pass |
| 3 | `807122347133`, `807122347133` | pass |

## Q6: wrong firmwares, seeds 1 and 2 (judged with the final `judge.py`)

| Wrong | Predicted | Flown: rules failed on both seeds | Both | Run |
|---|---|---|---|---|
| 1 one table entry | speed, current | speed, peak, time above, commutation (51 ms) | yes | `mt01-q6` |
| 2 other direction | speed | speed (200 %), commutation | yes | `mt01-q6` |
| 3 polling 1 ms | commutation, speed | speed (23, 33 %), peak (8.0, 7.3 A), time above, commutation (1.9 ms) | yes | `mt01-q6` |
| 4 no anti-windup | speed, one seed or neither | overshoot (28 %, 17 %) only | yes | `mt01-q6` |
| 5 no current limit | current | peak (12.9, 11.0 A), time above (48 ms) | yes | `mt01-re` |
| 6 no stall trip | trip | stall-trip | yes | `mt01-q6` |
| 7 restart at once | trip | stall-trip | yes | `mt01-q6` |
| 8 constant duty | speed, current | speed (56, 62 %) | yes | `mt01-q6` |

Dependence on the seed: every row above fails on both seeds by at least one rule far from its limit.
One single rule is near: polling's peak current on seed 2 is 7.25 A against 7.0, so that rule alone
would depend on the seed (the commutation rule fails it by 15 times). The first flight of row 5 (in
`mt01-q6`) is void as evidence: a fault of the variant froze the integrator.

## Q7: choices that change the log and obey the rules

1. Speed from the time between edges, or from a count per 10 ms (`DESIGN=1`): passes; speed error
   2.1 % against 0.2 %, overshoot 1.5 %.
2. Current limit by clamping the duty, or by switching the bridge off until the next look
   (`DESIGN=2`): passes, provided the integrator is held while it cuts (without that, overshoot
   22 %, and `mt01-re` failed it). Peak 5.06 A.
3. Commutation in the handler, or in a thread it wakes (`DESIGN=3`): passes; longest wrong pattern
   18 us against 14.
4. PI or another law (bang-bang with hysteresis, I plus feedforward): not flown.
5. Current from the high phase's signed value or from the largest of three; restart preset from
   zero or from the coasting speed: not flown.

The sketch pins none of the flown ones. It judges the bridge against the Hall code, so it forbids
commutation advance and sinusoidal drive: the statement must say "six-step on the Hall code".

## Found on the way

- `k_cycle_get_32() - last_edge` with the edge interrupt between the two reads underflows and trips
  the motor at random moments of the plan (first flight, `mt01-first`, at 3.9 s of `w1`). A student
  will write this. It is deterministic on the twin.
- A wrong table entry does not stall this motor (it runs at 60 % on the host, `plant.py`); "stalls"
  in the candidate's pass line was wrong.
- The hand speed needs the commutation term `3 p w L I / pi`, or it is 12 % off.

## Not found out

- The model's hooks take 32-bit writes. A firmware that writes TIM1 or GPIOD with 16- or 8-bit
  accesses, by DMA, or uses forced-output modes or complementary channels would be misread. Not
  tried. TIM1's CCER channel bits are read, its output modes (CCMR) are not.
- Whether a current limit looked at only every 1 ms passes. The rules were not flown against it.
- The ADC fed from C# at the start of each conversion (only fed from the monitor here), and why a
  conversion takes 106 us.

## Reproduce

```bash
export PATH=$HOME/lab-sessions/venv/bin:$HOME/Renode_Lab_DT-factory/factory/bin:$PATH
python3 -B plant.py                                   # Q0, 30 s
bash fly.sh <new-id> w1a:whole:1:10:- x1:whole:1:10:WRONG=1     # one pod
python3 -B judge.py OUT/w1a.plan OUT/w1a.log
python3 -B analyze.py OUT/lat.plan OUT/lat.log        # Q2, rows lat:lat:1:10:-
python3 -B compare.py h10.log h50.log h200.log        # Q4
```

The ADC cost rows (`adc/cost.sh`) need `MotorPlant.cs` copied beside `adc/`'s files before the upload;
`adc/run.sh` does not.

## Toward the scenario

**Level 1, "it turns".** Six-step on the Hall interrupts from the given table's notation (the student
derives the other entries), speed from the edges, a PI with clamps at a commanded speed under load.
Pure functions with a host suite: Hall code to (high, low) with invalid codes; rpm from a period; PI
step with clamps and held integrator. About 130 typed lines.

**Level 2, "it survives".** Current limit of both signs, anti-windup against that limit, stall trip,
latched until a new command. Pure functions: limit step (ceiling and floor), stall predicate without
the underflow, trip state machine. About 80 typed lines from level 1.

The probe with all of it is 207 non-blank lines (198 without comments), so both fit under 250.

| Check | Level | Evidence (all the model's log; the firmware cannot write it) |
|---|---|---|
| speed band, overshoot | 1 | `S` lines, plan |
| commutation in time, direction | 1 | `H` and `B` lines |
| no start without command | 1 | `B` lines, plan |
| current peak and time above | 2 | `ipk`, `over` in `S` lines |
| stall trip, stays off, restart | 2 | `B` lines after `C jam`, `C cmd` |

Processor budget: the passing runs' most was 137 s (design 2, seed 2; the probe 95 s), so **420 s**
per 13 virtual s run; wall 50 to 75 s on 2 CPU.

The twin cannot observe: the carrier, dead time, current ripple, analog noise and the converter's
sampling instant, heat (so an over-current harms nothing), Hall bounce and placement error.

Three things that could still kill it:

1. **The model misses a legal way of writing the bridge** (16-bit writes, output modes). A correct
   solution would fail with no visible reason. Settle first: hook all widths, fly five styles.
2. **The current limit is too easy or pins one design.** The reading is exact and instant; the peak
   at the jam (5.0 A, limit 7.0) depends on how fast a solution looks. A slow limiter and a
   bang-bang one must be flown before the numbers are fixed.
3. **Level 2 is too thin or its faults read as one.** A wrong table fails five rules at once, and
   the current limit is about 20 lines; the persona rounds decide.

Names: **ChipLoad** (the bite each tooth takes, which is what loads the spindle) or **SteadyCut**.
