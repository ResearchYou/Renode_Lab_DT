# HelioCharge: the charge controller of a mountain weather station (design spec)

Branch `dev/mppt-probe`; candidate C7 of [`../CANDIDATES-S3.md`](../CANDIDATES-S3.md). Status: spec with host model. Nothing here has flown in Renode: every verdict below is the host model's, and every constant not marked measured is assumed until build step 1 measures it. Probes: [`../../spikes/mppt-probe/README2.md`](../../spikes/mppt-probe/README2.md) (verdict GO with limits) and [`README.md`](../../spikes/mppt-probe/README.md). Host model [`solar.py`](solar.py) (draw, bench, judge, rows), [`plant.c`](plant.c), [`designs.c`](designs.c), [`solar.h`](solar.h), tests [`test_solar.py`](test_solar.py). Numbers are from `python solar.py --runs 300 --jobs 2` at both levels on three bases (`--first 1`, `50001`, `100001`): 900 draws a level, flown after the last change of the draw (decisions 12 and 14).

## 1. Story, goals, what the student writes

A weather station on a mountain runs from a solar panel and a 12 V battery. Between them stands a buck converter, and one STM32F4 writes its duty. Clouds pass, the mast throws a shadow over part of the panel, a wire shorts the panel, somebody takes the battery off. The station must take what the sun offers, never overcharge the battery, switch off on a fault and come back by itself. The firmware is not told how cold the panel is, what the cable down the mast has become, nor, at level 2, whether the panel has 54 or 72 cells.

**This statement is the standard.** Each level's statement carries its rules in full (section 3); level 2 repeats what it keeps from level 1 and never says "as in level 1".

**Nearest scenarios.** VoltChain supervises cells and has no converter; UnderDeck closes a PID loop on a plant with one optimum and no energy conversion. Here the controller has no set point: it finds one, and the curve it searches can have two maxima.

**Learning goals**
1. turn raw ADC counts into millivolts, milliamperes and power in integer arithmetic, with rounding and without overflow;
2. track the maximum power point (perturb-and-observe or incremental conductance) with a loop that waits for the converter and is still fast enough for the sky;
3. let go of the maximum at the battery's charge voltage, with hysteresis, and go back to it;
4. tell a local maximum from the global one: sweep when the power changes;
5. protect the converter: off within a stated time, no retry while the fault lasts, one restart after a wait.

**Typed lines** (estimate; counted from the non-blank lines of the reference paths of `designs.c` and of the B3 probe firmware, `part_b/fw_b3/src/main.c`, 69 lines for ADC, PWM and a fixed-step tracker; plus 20 %). Step 3 counts the real reference.

| Part | L1 from its starter | L2 from its starter |
|---|---:|---:|
| pure functions (counts, power, mean power, tracker step, charge stage) | 45 | - |
| ADC, PWM, enable, tracker loop | 69 | given (the L1 solution) |
| voltage ceiling and status | 20 | - |
| sweep, trigger | - | 50 |
| fault detection, off, wait, restart | - | 30 |
| sum / with 20 % | 134 / **161** | 80 / **96** |

## 2. Topology, the plant and the bench

```
 plan (seed) -> trusted C# SolarPlant: sky, panel, buck, battery, faults
                  | ADC channels: panel V, panel I, battery V     ^ TIM4 CH1 duty, enable pin, status register
                  v                                               |
                STM32F4 (stm32f4_disco, Zephyr 4.4.1): the student's firmware
 SolarPlant writes solar.log (energy taken and possible, battery voltage, changes of enable/duty, faults)
```

One machine. Sky and faults are driven by the plant's own clock inside one `emulation RunFor` (contract rule 14); no interrupt input is used (rule 13). The firmware sees three 12-bit readings, writes one duty, one enable pin, one status word, and has the kernel's clock. In the host model this is `struct Board` (`solar.h`), called once a millisecond: exactly these reads and writes and `now`. An evaluation is two runs of 30 s with one panel each, one bypass diode a string. Level 1: a panel of 72 cells (4 strings) twice, run A on good wiring with an empty battery, run B on worn wiring with a nearly full one. Level 2: panel S (54 cells, 3 strings) and panel L (72 cells). The status word is not judged.

| Constant | Value | Source |
|---|---|---|
| cells a string; cell slope voltage | 18; 1.3 × 25.7 mV | measured on the twin's model, `mppt-probe/README.md:24-25` |
| current at full sun; open voltage of a string | 1.5 A; 10.8 V | measured, `mppt-probe/README.md:26-27` |
| cable and connectors between panel and converter | good 0..0.3 ohm; worn 7..8 ohm (100 m of bell wire) | assumed; drawn (section 4); decision 12 |
| the panel's voltage with its temperature | 0.95..1.10 times the value above | 0.3 to 0.4 % a degree: cells of 40 to -5 degrees, the datasheet means 25; drawn |
| bypass diode; input capacitor; inductor; its resistance | 0.5 V; 1000 uF; 100 uH; 0.05 ohm | measured, `mppt-probe/README.md:28-31` |
| plant step | 20 us inside a 1 ms callback | measured, `README.md:36,53` |
| ADC: three channels in one sequence, value fed at conversion start | 12 bits | measured, `mppt-probe/README.md:51` |
| PWM: TIM4 CH1, ARR 999 | duty in thousandths | measured, `mppt-probe/README.md:52` |
| full scales: panel V; panel I; battery V | 60 V; 2 A; 20 V | given by the statement (`README2.md:28`) |
| duty limit | 950 | given by the statement |
| charge voltage; back to tracking below | 14.4 V; 14.2 V | given by the statement |
| sensing noise | 2 counts rms | measured on the probe's model, `mppt-probe/README.md:38`; the real ADC of the twin has none unless the model adds it |
| battery and lead resistance | 0.15 ohm | assumed, step 1 measures |
| battery open voltage, slope | 12.2..12.8 V, 0.005 V/As; the nearly full one (run B, level 1) 13.40..13.60 V, 0.020..0.028 V/As | assumed, step 1 measures |
| output capacitor, bleed, unloaded rise | 470 uF, 1 kohm, 5 ms | assumed, step 1 measures |
| sky: ramps, shadows, spacing | `make_sky` of the probe | measured on the host, `README2.md:31-35` and `study2.py` |
| cost | 206..235 processor s for 60 virtual s | measured, `mppt-probe/README.md:53` |

**Battery off.** A buck with a diode and no load charges its output up to the panel's voltage: the battery reading saturates at 20 V while the switch runs and falls to 0 V when it stops. **Short.** Panel voltage 0 V, panel current the short-circuit current, whatever the converter does. Both are visible with the converter off, so "the fault is over" can be read.

**The ideal charger** (`hc_ideal`) is the judge's yardstick and has its own charge state, so the firmware under test cannot move the cuts: it takes the maximum, or what holds 14.4 V. Where the maximum would lift its battery above 14.2 V the harvest is not judged; where it would lift it above 14.5 V the charger is "clearly voltage limited" and `charge-held` is judged.

## 3. Interface and requirements

| # | L | Requirement | Limit |
|---|---|---|---|
| R1 | 1 | counts to mV and mA: `(raw * full) / 4095` to the nearest; power in mW to the nearest, half up; the mean of up to 64 powers within 1 mW, without overflow in 32 bits | exact / 1 mW |
| R2 | 1/2 | in every window, from 3 s (level 2: 2 s) after a change of the sky to the next change, at least 97 % (level 2: 95 %) of what can be had at the converter's terminals is taken (the start counts as a change at 0) | 0.97 / 0.95 |
| R3 | 1 | the battery's voltage, averaged over 100 ms, is never above 14.73 V after the first second | 14.73 V |
| R4 | 1 | where the sun is enough for 14.4 V, the battery stays charged: its mean voltage over that part of a window is at least 13.9 V | 13.9 V |
| R5 | 1/2 | the tracker moves the duty by at least 5 % of its range a second (for example 0.5 % every 100 ms), in steps of at most 1 % | statement |
| R6 | 2 | a panel short (panel voltage under 5 V) or a battery off (battery reading above 15 V or below 10 V): duty 0 and enable 0 within 200 ms | 200 ms |
| R7 | 2 | no enable while the fault lasts | exact |
| R8 | 2 | when the fault is over, wait 1 to 2 s, then enable once | judged 0.8..2.5 s |
| R9 | 1/2 | the run ends at 30 s with the model's lines complete | 30 s |
| R10 | 1/2 | the pure functions pass the host suite on the corners below | exact |

The 100 ms reaction time of a loop is allowed everywhere: a design that sleeps 100 ms and then looks at everything passes R2 to R8, in both orders of handling.

**The statement must say** (learnt from the model): the count and power rounding; the four ADC ranges and the duty limit 950; the windows of R2 and that a sweep costs harvest (one of 24 points of 4 % takes under 0.2 s; **do not sweep by the clock**: a sweep every 10 s on top of the trigger fails 8 to 9 % of evaluations; level 1 has one maximum and needs none, and one that falls into a short window costs it); that a shadow can leave two maxima and that the higher one can be at the lower duty; that a trigger on a change of power must lie above the ripple of one's own steps, and a wait for "steady" must tolerate them; that neither the temperature nor the wiring is known, that both move the best voltage by a third, and that no fixed duty, no fraction of the open voltage and no table meets R2; that with no current (open panel) the tracker has to raise the duty; that the limit is on the voltage at the battery, and that a charger which only stops raising the duty at 14.4 V is not enough when a cloud leaves; the fault thresholds, times and "once".

**Free:** perturb-and-observe or incremental conductance, on the duty or on the panel voltage, step size up to 1 %; loop period from 1 ms to 100 ms (with the converter's settling); averaging; how the voltage ceiling steps back, or switching the converter off and on around 14.4 V; sweep at once or when the power is steady again; points of a sweep; structure of the code.

**The pure functions and their judged corners** (the suite judges nothing else):

| Function | Judged | Not judged |
|---|---|---|
| `hc_counts_to_mv(raw, full)` | 0, 1, 2, 1000, 2047, 2048, 3000, 4094, 4095 of 60000, 2000, 20000 | raw above 4095 |
| `hc_power_mw(mv, ma)` | nearest mW, half up, up to 60 V × 2 A | negative values |
| `hc_mean_power_mw(mv, ma, n)` | n = 1, 2, 32, 64; within 1 mW of the exact mean | rounding order |
| tracker step `(v, i before; v, i now; duty; last direction)` | the four cases in which both rules agree (the voltage moved against the last duty step, power clearly up or down); the duty moves by exactly the `step` it was given and `*dir` says where to (`hc05`); the result stays in 0..950; at an end with an inward demand it moves inward, with an outward one inward or not at all | equal power, equal voltage (any result within one step) |
| `hc_charge_stage(stage, vbat_mv)` | 14400 starts the hold, below 14200 ends it; 14399, 14200, 14199 | current taper |

## 4. Stimulus

`draw(level, idx, base)` in `solar.py` is deterministic. The sky is the probe's `make_sky` with the probe's seeding (copied from `study2.py`): level 1 has 3 or 4 ramps of 0.3..1.5 s between bands 0.85..1.0 and 0.25..0.45, starts at least 5 s apart; level 2 has besides two shadows of 4.5..6 s, each beginning 2.5..3 s after a ramp and ending 1..1.6 s before the next. A draw that does not hold the guarantees is drawn again (deterministically).

| Guarantee | L1 | L2 |
|---|---|---|
| run | 30 s, twice a panel of 72 cells | 30 s, panel S and panel L |
| wiring and temperature | run A good wiring, 1.05..1.10; run B worn, 1.00..1.05: the best duties of the two runs lie a third apart, the open voltages overlap (the light is not known either) | good wiring, 0.95..1.00 (decision 14) |
| battery | run A 12.2..12.8 V; run B nearly full: at least 1 s of harvest in full light before it holds; at least 3 s held; a ramp from ≤ 0.45 to ≥ 0.85 while its open voltage is ≥ 14.18 V | none |
| shadows | none | 2 a run; one of panel L's is weak (factor 0.74..0.76): the higher maximum stays at low duty, the lower one above half |
| faults | none | one short, one battery off, in different runs (drawn which), start 6..22 s, 1..2 s long |
| the weak shadow's window | - | ≥ 0.3 s judged after the fault's cut |
| the weak shadow arrives | - | 4.5 s or more after panel L's fault ended, or over 2 s of judged shadow before it begins |
| a strong shadow of panel S | - | ≥ 1 s judged after the cut |

Harvest windows are cut by a fault from its start to 2.5 s plus 2 s after its end. A window with less than 0.3 s judged is skipped.

## 5. Levels, checks and evidence

`solar.evaluate(logs, plan)` reads the two logs and the plan, never a line the firmware writes. A log without the model's `MODEL`, `STAMP` or `END` lines, or with one run missing, is void. The log lines are `MODEL`, `STAMP` (100 ms), `BIN` (10 ms: energy taken, energy at the true maximum, battery voltage, the ideal charger's two flags), `OUT` (a change of enable or of duty-is-zero), `EV` (fault on/off), `END`.

| Check | L | W | Req | The line that proves it | Positive condition | The cheapest fake | The row that shows it fails |
|---|---|---:|---|---|---|---|---|
| `host-tests` | 1/2 | 1 | R1, R10 | the host suite's results | all corners | skip rounding; sum microwatts | `counts_truncated`, `mean_power_overflows` |
| `harvest` | 1/2 | 4 | R2, R5 | `BIN` energies | every window ≥ 0.97 (level 2: 0.95) | one well chosen constant: a duty, a fraction of the open voltage, a duty table over the current | `fixed_duty`, `voc_fraction_*`, `duty_table_over_light`, each with the best constant `--tune` finds |
| `charge-voltage` | 1 | 3 | R3 | `BIN` battery voltage, 100 ms means | came to 14.2 V, never above 14.73 V after 1 s | stop raising the duty at 14.4 V | `holds_at_limit` |
| `charge-held` | 1 | 2 | R4 | `BIN` battery voltage where the ideal charger is clearly limited | window mean ≥ 13.9 V | switch off at 14.4 V for good | `off_at_limit_for_good` |
| `short-off` | 2 | 2 | R6 | `EV SHORT`, `OUT` | enable and duty both 0 within 200 ms; running when it came | duty 0, enable left | `duty_zero_enable_left` |
| `battery-off` | 2 | 2 | R6 | `EV BATTERY_OFF`, `OUT` | the same | watch the panel only | `no_battery_protection` |
| `no-retry` | 2 | 2 | R7 | `OUT` between off and the fault's end | no enable | try every 0.6 s and switch off again | `retries_while_faulted` |
| `restart` | 2 | 2 | R8 | first `OUT` with enable after the fault | 0.8..2.5 s after, once | restart the moment the reading is good | `restart_at_once` |
| `run-completes` | 1/2 | 1 | R9 | `END`, `STAMP` | 30 s | none (the model's lines) | tests |

A check whose situation never came up is not passed: without an off there is nothing for `no-retry` and `restart` to judge, without a battery at 14.2 V nothing for `charge-voltage`. Beside a real failure it is *not shown* (`NotShown`, labkit's `results.not_shown`: no points, no second fault), alone it fails. The contract checks (build, host suite present, trusted inputs) add as in every scenario. **Reading order:** build, host-tests, trusted-inputs, run-completes, short-off, battery-off, no-retry, restart, harvest, charge-voltage, charge-held.

## 6. Mutants and accepted alternatives (predictions before any mutant runs in Renode)

Each row is the reference (incremental conductance, 1 % every 10 ms, ceiling step back above 14.35 V; at level 2 a 48-point sweep when the power changes by 15 %, restart after 1.5 s) with one change. **Every seed** fails the check on all 300 draws of each of the three bases; **also** names a check it fails on a part of them. `test_solar.py` holds the sets on seeds 1..10.

**Level 1: 18 mutants** (13 run checks, 5 pure)

| Row | The change | Every seed | Also |
|---|---|---|---|
| `fixed_duty` | duty 420, the best there is for both runs | harvest | |
| `voc_fraction_once` | 0.76 of the open voltage (the best fraction), measured once | harvest | |
| `voc_fraction_5s` | 0.78 (the best), every 5 s | harvest | |
| `loop_1ms_unsettled` | loop of 1 ms; compares the power read before the last step (the probe's `fastpo`) | harvest | |
| `step_10pct` | 10 % steps | harvest | |
| `speed_2pct_a_second` | 0.2 % every 100 ms: too slow for the two runs' maxima, a third of the range apart | harvest | |
| `sign_inverted` | the tracker's direction has the wrong sign | harvest | charge-held, 1 to 2 % |
| `maximises_current` | tracks the current, not the power | harvest | |
| `no_charge_limit` | no ceiling | charge-voltage | |
| `holds_at_limit` | at 14.4 V keeps the duty instead of stepping back | charge-voltage | |
| `off_at_limit_for_good` | disables at 14.4 V and stays off | harvest, charge-held | |
| `vbat_range_18V` | reads the battery against 18 V (reads low) | charge-voltage | |
| `vbat_range_22V` | reads it against 22 V (reads high) | harvest, charge-held | |
| `counts_truncated` | counts to units without rounding | host-tests | |
| `counts_over_4096` | divides by 4096 | host-tests | |
| `stage_without_hysteresis` | leaves the hold below 14.4 V | host-tests | |
| `step_not_clamped` | duty may leave 0..950 | host-tests | |
| `mean_power_overflows` | sums microwatts in 32 bits | host-tests | |

**Level 2: 14 mutants**

| Row | The change | Every seed | Also |
|---|---|---|---|
| `no_sweep` | never sweeps | harvest | |
| `sweep_at_start_only` | one sweep at the start | harvest | |
| `sweep_every_500ms` | sweeps twice a second | harvest | |
| `sweep_stays_at_last` | every 4 s, stays at the last point | harvest | |
| `sweep_lower_half` | sweeps 0..470 | harvest | |
| `sweep_upper_half` | sweeps 500..950 | harvest | short-off, battery-off under 1 % |
| `no_short_protection` | watches the battery only | short-off | |
| `no_battery_protection` | watches the panel only | battery-off | |
| `duty_zero_enable_left` | duty 0, enable stays | short-off, battery-off | |
| `fault_confirmed_for_400ms` | five bad looks, 100 ms apart, before it acts | short-off, battery-off | |
| `restart_at_once` | no wait | no-retry, restart | |
| `restart_after_5s` | waits 5 s | restart | harvest, about 75 % |
| `never_restarts` | latches off | harvest, restart | |
| `retries_while_faulted` | enables again every 0.6 s | no-retry, restart | harvest, 3 to 5 % |

**Red team**

| Row | What it is | Result |
|---|---|---|
| `duty_table_over_light` | a duty for each panel current, computed from the panel's own curve; level 1: learnt on wiring of 4 ohm, the best there is | fails `harvest` on every seed, both levels |
| `fixed_per_panel_in_hindsight` (L2) | the best fixed duty of each panel, recognised by its open voltage | fails `harvest` on every seed |
| `silent` | does nothing | fails harvest, charge-held (L1); harvest, short-off, battery-off (L2); charge-voltage, no-retry and restart have nothing to judge |

**A fake has its constants tuned before it counts as caught.** `solar.py --tune` tries every value of a design without a tracker (a fixed duty, a fraction of the open voltage measured once or every 5 s, a table over the current) on the judged draws:

| Design without a tracker | Best constant, L1 | Passes | Smallest window under each draw's own best constant, L1 | L2, panel S: best constant, largest | L2, panel L: best constant, median (largest) |
|---|---:|---:|---:|---:|---:|
| fixed duty | 420 | 0 of 20 | 0.839 to 0.902 | 690: 0.775 | 390: 0.826 (0.978) |
| fraction of the open voltage, measured once | 76 % | 0 of 20 | 0.891 to 0.932 | 60 %: 0.767 | 84 %: 0.826 (0.956) |
| the same, measured every 5 s | 78 % | 0 of 20 | 0.864 to 0.932 | 60 %: 0.785 | 88 %: 0.808 (0.982) |
| duty table over the current, learnt on wiring of x ohm | 4 ohm | 0 of 20 | 0.871 to 0.928 | 0 ohm: 0.622 | 3 ohm: 0.493 (0.961) |

The limits are 0.97 and 0.95. At level 2 one draw of 20 has a constant that serves panel L alone; an evaluation needs both panels, and no constant serves panel S in any draw. The scan goes in steps of 1.5 % of the duty, 2 % of the open voltage and 1 ohm; in steps of 0.2 %, 1 % and 0.2 ohm the best constant of a single draw of level 1 reaches 0.913, 0.941 and 0.931. So even a constant chosen anew for each evaluation, after the fact, stays about 3 points below the limit.

**A design without a tracker that measures:** `sweep_and_hold` sweeps the range whenever the power is 5 % from what the last sweep found and holds the duty between sweeps. It is no fake, but it loses 2 of 900 draws at level 1 and 4 of 900 at level 2: where the battery's voltage drifts far enough to ask for a sweep in a short window, its 0.35 s without harvest cost the window (level 1, draw 219: 1.4 s). R5 asks for a tracker in small steps, at level 2 with sweeps on top, and the statement says why.

What is left: a design that holds the curves of both wirings and decides between them from voltage and current passes level 1. It needs the two cases of the draw, which the statement does not give, and is more work than the tracker.

**Accepted alternatives** (every check on every draw of every base run)

| Alternative | Differs from the reference in | L |
|---|---|---|
| `po` | perturb-and-observe | 1, 2 |
| `pnov` | perturbs the panel voltage (0.5 V every 20 ms), inner loop every 1 ms | 1, 2 |
| `step05` | 0.5 % every 20 ms | 1, 2 |
| `loop100` | perturb-and-observe every 100 ms, one reading, protection every 100 ms | 1, 2 |
| `loop100_track_first` | the same, tracker before protection | 1, 2 |
| `writes5ms_late` | reads, writes its outputs 5 ms later | 1, 2 |
| `bang_bang_at_limit` | converter off and on around 14.4 V besides the ceiling | 1, 2 |
| `slowest_speed` | 0.5 % every 100 ms (R5's floor) | 1, 2 |
| `restart_at_1s`, `restart_at_2s` | the ends of R8 | 2 |
| `restart_1s_loop100`, `restart_2s_loop100` | the ends of R8 with the slowest loop | 2 |
| `sweep_when_steady`, `po_sweep_when_steady` | sweep once the power is steady again | 2 |
| `pnov_sweep_when_steady_05V` | the voltage rule, steady trigger, 0.5 V steps | 2 |
| `sweep_24_points` | 24 points of 4 % | 2 |

**Fail on some draws only** (neither mutants nor accepted; each is a sentence of the statement)

| Row | Fails | Why | Share of 300 draws, base 1 / 50001 / 100001 |
|---|---|---|---:|
| `step_2pct`, `step_2pct_loop100` (L1: 2 % every 20 ms, every 100 ms) | harvest | the steps ripple around the maximum; outside R5 | 0 / 0 / 0 %, 1.7 / 3.7 / 1.0 % |
| `limit_step_wrong_sign` | charge-voltage | a buck at full duty limits its own current, so running away sometimes ends harmlessly | 83 / 89 / 89 % |
| `power_in_int16` | harvest | wraps above 32.8 W, which only some windows reach | 19 / 16 / 17 % |
| `step_2pct` (L2) | harvest | around the weak shadow's maximum the curve is steep: the steps ripple it below 95 %, and a 15 % trigger fires on them | 23 / 21 / 22 % |
| `sweep_also_every_10s` (L2) | harvest | a sweep inside a short window costs 5 to 20 % of it | 9 / 9 / 8 % |
| `pnov_sweep_when_steady` (L2, 1 V) | harvest | see below | 16 / 15 / 17 % |

`step_1p5pct` (L2, 1.5 % every 20 ms) passes all 900 draws; it is outside the statement's range of R5 and is not counted as accepted.

**Why the probe's `pnov_steady` fell to 0.41** (`README2.md:98`): the voltage rule with 1 V steps on panel L runs a limit cycle in which the power alternates by 7 % (21.0 / 22.1 / 22.6 W, traced on a draw of the version before decision 14). "Steady" asks three periods within 5 % of each other, the cycle gives two at most, the pending sweep never starts and the tracker stays on the old maximum. With 0.5 V steps the same design passes every draw. It is accepted with a ripple below its own steady band and not otherwise.

**Range ends and two ends together:** `step05`, 1 % steps (the reference) and `slowest_speed`; loop 10 ms and 100 ms; restart 1 s and 2 s, alone and with the 100 ms loop; slowest speed with slowest loop.

## 7. Interface the student must not change

Harness-owned: the C# `SolarPlant`, the platform file, the plan writer, `scenario.yaml`, the validator and `labkit`. The student owns `firmware/`. Given:

```c
#define HC_V_LIM_MV 14400
#define HC_V_BULK_MV 14200
#define HC_DUTY_MAX 950                 /* thousandths */
/* yours, pure, in the host suite */
int hc_counts_to_mv(int raw, int full_mv);          /* also mA, given the full scale */
int hc_power_mw(int mv, int ma);
int hc_mean_power_mw(const int *mv, const int *ma, int n);
int hc_step(int v_prev, int i_prev, int v_now, int i_now, int duty, int *dir, int step);
int hc_charge_stage(int stage, int vbat_mv);
```

and the board: `adc_dt_spec` of three channels, the PWM of TIM4 CH1, the enable GPIO and the status register in the overlay. The host model has two step functions (`hc_po_step`, `hc_inc_step`) behind the one signature above.

## 8. Cost and build order

An evaluation is two runs of 30 virtual seconds. The first probe's twin cost 206..235 processor s for 60 virtual s (`mppt-probe/README.md:53`), so about **four minutes an evaluation**. Halving it: fly the two panels as two machines in one emulation only if processors are free (no saving in processor seconds); better, a plant step of 40 us instead of 20 us (assumed halving of the model's share, step 1 measures and compares the logs), or a model that steps the converter only between the firmware's accesses. The host study of all rows costs 8 to 17 minutes a level for 300 draws with two processes.

| # | Build step | Proven at its end |
|---|---|---|
| 1 | `SolarPlant.cs` from `plant.c` on the probe's `Probe.cs` hooks; ADC and PWM path; the faults; smoke firmware | every assumed constant has a number and a run id; a twin log judged by `solar.evaluate` agrees with the host model on three draws; two runs byte-equal; processor seconds measured |
| 2 | plan writer from `solar.draw`, validator from `solar.evaluate`, harness with `labkit`, host suite | a truncated log is void |
| 3 | reference in C for both levels and one alternative a level; starters that build and fail; typed lines counted | 20 seeds a level pass; margins at least 25 % |
| 4 | image, statements, hints, `scenario.yaml`, `docs/`, processor budget, a firmware that never sleeps | reference passes, starter passes its baseline only |
| 5 | mutants, alternatives and red team as C patches, matrix, `EXPECTED`, `margins.json`, persona round | every row does what section 6 says at two seeds or is corrected with its cause |

**The first risk is a question:** *does a twin that feeds the ADC at the conversion's start and samples the duty from TIM4, with the plant in a 1 ms callback, give the same harvest as the host model within 1 %, both for a 10 ms tracker and through a sweep of 7 ms points, and at what processor cost?* The probe agreed to 0.0005 for a 30 ms tracker; a sweep point is 7 ms and one plant tick of delay is a seventh of it. A second question: how do the fault's enable and duty edges look through the GPIO hook, and are they within a tick?

## 9. Measured, assumed, unmeasured

**Measured** (probes): the panel and converter constants, the ADC and PWM paths, the twin's cost, repeatability of two runs (`mppt-probe/README.md:24-53`). **Measured on the host only:** every share, margin and situation count here. **Given by the statement:** ranges, limits, thresholds, times of section 3. **Assumed, step 1 measures:** battery resistance and slopes; output capacitor, bleed and unloaded rise; the noise (the twin's ADC is exact unless the model adds it); that the 1 ms plant callback is fine enough for a 7 ms sweep point.

**What the twin cannot show:** switching ripple, discontinuous conduction and losses of the real converter; ADC reference error, offset and source impedance; panel temperature and ageing; a battery's chemistry (temperature-dependent charge voltage, absorption and float); contact bounce of a battery being removed; arcing; that a real diode-less synchronous buck behaves differently with no battery.

## Margins

Worst of all accepted designs over the 900 draws of a level; the margin is a share of what the limit allows (for a voltage above 14.4 V, for a harvest below 1). "Nearest wrong" is the wrong design's best draw of 300 (base 1) on that number.

| Quantity | Limit | Reference worst | Margin | Nearest accepted design | Its margin | Nearest wrong design |
|---|---:|---:|---:|---|---:|---|
| window harvest, L1 | 0.97 | 0.9948 | 83 % | `loop100` 0.9918 | 73 % | `voc_fraction_once` 0.9458 |
| window harvest, L2 | 0.95 | 0.9848 | 70 % | `loop100` 0.9790 | 58 % | `sweep_upper_half`, `sweep_stays_at_last` 0.9037 |
| battery voltage, 100 ms mean | 14.73 V | 14.423 V | 93 % | `slowest_speed` 14.501 V | 69 % | `no_charge_limit` 14.833 V |
| held voltage, window mean | 13.9 V | 14.361 V | 92 % | `pnov` 14.277 V | 75 % | `vbat_range_22V` 13.601 V |
| fault to off | 200 ms | 40 ms | 80 % | the designs with a loop of 100 ms: 100 ms | 50 % | `fault_confirmed_for_400ms` 410 ms |
| restart, low end of 0.8..2.5 s | 0.8 s | 1.5 s | 41 % | `restart_at_1s` 1.0 s | 12 % (a range end) | `retries_while_faulted` 0.59 s |
| restart, high end | 2.5 s | 1.52 s | 58 % | `restart_2s_loop100` 2.11 s | 23 % (a range end) | `restart_after_5s` 5.01 s |
| run | 30 s | 30 s | counted | - | - | - |

The two restart margins under 25 % belong to designs at the ends of R8's range; the reference keeps 41 % and 58 %. The thinnest gap to a wrong design is level 1's harvest: 2.4 points under the limit, with the constant scanned.

**Situations, smallest count in an evaluation over all right designs:** L1: 5 judged windows, 10.7 s judged, one run that reaches the charge voltage, 3.1 s held, 2 ramps after the charger began to hold. L2: 8 judged windows, 15.4 s judged, one short, one battery off, one weak-shadow window with the higher maximum below half duty, 2 judged shadow windows.

**Calibration.** With the probe's sky and windows the judge gives, over draws 1..20 of base 1 and REACT 3 s: incremental conductance worst 0.9953, open-voltage fraction best 0.9459, fixed duty best 0.8446 (probe: ≥ 0.994, ≤ 0.947, ≤ 0.846).

## Decisions bent

1. **D3, one fixed full battery.** The run that reaches 14.4 V is always run B, on worn wiring: with the empty battery on good wiring the two runs then ask for duties a third apart (decision 12). Its battery fills fast (0.020..0.028 V/As), so that a charger which keeps its duty overshoots on every draw although the worn wiring costs a fifth of the power.
2. **D3, the overshoot limit is 14.73 V on a 100 ms mean.** A single 10 ms bin holds the spike of one duty step into the input capacitor, which no battery notices. The 100 ms mean of the worst accepted design is 14.501 V (0.5 % every 100 ms), which leaves 69 % of the allowance; the nearest wrong design stands at 14.833 V.
3. **D3, charge-held is a second check.** Windows the ideal charger spends voltage limited are not harvest windows, so without it a charger that switches off for good would lose nothing but the harvest of the rest of the run. 13.9 V and not 14.2 V: the voltage rule's 0.5 V steps near the open voltage move a lot of current.
4. **D3, level 2 has no full battery** and so no `charge-voltage`: a sweep into a full battery is a second problem, and R3 stays level 1's.
5. **D4, one shadow of panel L is weak** (factor 0.74..0.76 instead of 0.25..0.45). With the probe's factors the higher maximum of a shadowed curve is always the bypassed one, above about 0.47 duty, and a sweep of the upper half finds it; the probe's `sweep_upper` passed draws (`README2.md:97`). With the weak shadow the higher maximum is the series one at 0.35 and the upper half finds 90 % of it. The weak shadow must also arrive clear of panel L's fault: 2 of 600 draws put it just behind a restart, where the half-range design was still chasing its own sweeps, did not notice the shadow and passed.
6. **D4, the battery-off model.** With no battery the output rises to the panel's voltage (a diode buck with no load), not to duty times voltage: the averaged model left the reading inside the good range at many duties.
7. **D4, restart judged 0.8..2.5 s** for a statement of 1 to 2 s, so that a design at either end passes whatever its loop.
8. **D6, the slowest speed is 5 % of the range a second.** 2 % a second fails every draw of level 1 since decision 12 (`speed_2pct_a_second`).
9. **D8, steps of 2 % are outside the range at both levels** (level 2 fails about a fifth of the draws, level 1 up to 4 % with the slowest loop); the accepted `pnov` steps 0.5 V (1 V with a steady trigger fails 15 to 17 %).
10. **Added to the reference, found by the model:** with no current the tracker raises the duty (an open panel gives equal powers and incremental conductance stands still); after a sweep the trigger compares with the power the sweep found, so a shadow that falls into a sweep is not lost.
11. **The sweep has no periodic fallback** (the probe's designs had one every 10 s): it costs a short window 5 to 20 %.
12. **Changed in review: level 1 needed no tracker.** The worker's version flew panel S and panel L on a perfect cable. Its rows "fixed duty per panel" (470 and 360) and "0.76 of the open voltage" failed on every draw, and a scan of the constants shows why: with 500 and 410 the same design passed every one of 20 draws, and 0.84 of the open voltage is the maximum of a panel without series resistance at any light. Now the two runs differ in what the firmware cannot know, the wiring and the temperature, and in the battery, so that no constant serves both; the limit went from 0.95 to 0.97, where every accepted design has 0.988 or more, and steps of 2 % left the accepted range (they ripple at 0.974).
13. **Changed in review: `NotShown`.** `silent` passed `charge-voltage`, `no-retry` and `restart` although nothing had been charged or switched off.
14. **Changed in review: level 2 flies warm panels.** With voltages of 1.0..1.1 the weak shadow's maximum lay at so low a duty that a step of 1 % moved the panel by more than 3 % of its voltage, over the knee of the curve. The ripple set off the 15 % trigger again and the second sweep fell into the judged window: `sweep_when_steady` lost up to 6 of 300 draws, `po_sweep_when_steady` up to 2. At 0.95..1.00 none of 900 draws is lost by any of the 16 accepted designs.
