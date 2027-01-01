# MedPanel: an infusion pump's alarm panel (design)

A hospital infusion pump has one STM32F4 Discovery board, a two-line display, a rotary encoder with a push switch, and silence and acknowledge keys. A trusted pump plant tells the panel the flow, reservoir, line pressure, air and battery. Occlusion and air are high priority, a low reservoir medium and a low battery low. Conditions clear or persist, a silence runs out, and an operator turns the knob during an alarm [SPEC section 1]. The participant writes `src/mp_pure.c` and `src/medpanel.c`; the instructions are the statements of [level 1](../ide/problem/problem.md) and [level 2](../levels/2/problem/problem.md). The evidence is in [INSTRUCTOR.md](INSTRUCTOR.md).

## Parts and trust

```
  plan from MP_SEED (panel.draw)
        |
        v
  PanelPlant.cs (trusted) -- panel.log --> panel.evaluate
     ^   |  pump snapshot (registers at 0x50000000) -> mp_pump_read
     |   v
  STM32F4: firmware (student src/mp_pure.c, src/medpanel.c)
           harness src/main.c, src/mp_io.c, include/, prj.conf, overlay, CMakeLists.txt
     display writes over SPI1 -> PanelDisplay -------- send the D lines
     buzzer and lamp on PB5 and PB6 (GPIO outputs) --- send BZ and LAMP lines
  console on USART4: not graded
```

`PanelPlant.cs` is the trusted plant, the model of `panel.Sim` in `trusted/model/panel.py` [SPEC section 2; docs/TRUSTED.md]. It plays the plan drawn by `panel.draw(level, seed)` and writes `panel.log`: pump state `S`, operator events `EV`, input edges `IN`, display frames `D`, output edges `BZ` and `LAMP`, a `STAMP` every 100 ms and `END` [SPEC section 2; docs/TRUSTED.md]. The firmware reads the pump snapshot through `mp_pump_read`, which reads the five read-only registers at `0x50000000`; it never sees the seed, the plan or the future [docs/TRUSTED.md]. The console is not graded [SPEC section 2, section 5].

The grader trusts the harness files (`src/main.c`, `src/mp_io.c`, `include/medpanel.h`, `include/mp_pure.h`, `prj.conf`, the overlay and `CMakeLists.txt`), replaced before the build; the plan drawn before the pod; `panel.log`, written by the plant; and the finish marker `PANEL_PLANT_FINISHED` in `renode.log` with Renode's exit [SPEC section 7; docs/TRUSTED.md]. The participant shapes the text of its display writes and output edges, but not the log file itself [docs/TRUSTED.md].

## The panel in brief

Row 0 holds `RATE=`, `FLOW=` and the step `S=` in 24 columns; row 1 holds `ALARM NONE` or the highest-priority alarm with its priority letter and name [SPEC section 3]. The conditions, thresholds, directions, priorities, exact column layout and worked examples are in the statements, not copied here [SPEC section 3; level 1 statement].

The operator turns the quadrature encoder, presses its push switch, and presses silence and acknowledge. A decoded quarter step changes the set rate by the current step (1 or 10 mL/h), starting from 60 mL/h and clamped to 10..250 mL/h; the push switch toggles the step [SPEC section 3; `RATE_INIT`, `RATE_MIN`, `RATE_MAX`, `STEP_LOW`, `STEP_HIGH`]. Bounce is physical: an encoder bounce moves one line only, inside a drawn 5..20 ms window, and a key adds 1 to 4 closures in that window [SPEC section 2; `BOUNCE`]. Level 2 adds the alarm rules: a 100 ms minimum duration on both edges, hysteresis between trip and clear thresholds, a latch cleared by acknowledge, silence for 2.0 s, re-alarm at expiry, a per-priority buzzer pattern and an alarm lamp [SPEC section 3; `MIN_DUR`, `SILENCE`, `BUZZ_HALF`].

## The two levels

Level 1, "read the knob, show the state", teaches a quadrature decoder from a state table, a debouncer for key contacts, the raw alarm truth table and priority selector as pure functions with a host suite, the status line and set rate, and the push switch's step [SPEC section 1]. Its alarm row has no memory, sound or lamp; each condition is shown while raw past trip, the highest priority when several hold, `ALARM NONE` otherwise [SPEC section 1; level 1 statement R3]. The level 1 reference stays under the 250-line cap [SPEC section 1].

Level 2, "alarms that behave", starts from a working level 1 solution and adds qualification with hysteresis and the 100 ms minimum duration on both edges, the latch, acknowledge, silence and re-sound, the per-priority buzzer, the lamp, and the rule that a turn during an alarm changes only the set rate [SPEC section 1; level 2 statement]. The level 2 reference also stays under the 250-line cap [SPEC section 1].

## The run

A plan is drawn by `panel.draw(level, seed)` from `MP_SEED`, separately for each level [SPEC section 4]. Every run lasts 20.7 s of virtual time [SPEC section 4; docs/MEASUREMENTS.md, `mp08-ref-l1` virtual s 20.7]. The plan holds four turns (counts 4, 5, 3, 3, one fast, one during the battery alarm); two push presses with even and odd bounce, each followed by a turn; four spikes of 50 to 70 ms, one per condition; four hover-offs and four hover-ons; one clear before acknowledge and four acknowledges; one silence that finds an alarm and one ignored; two overlaps; and 137 to 211 input edges [SPEC section 4]. Blocks A to D raise occlusion and clear it before the acknowledge, overlap air and reservoir with silence and acknowledge, overlap three conditions, and raise battery alone with a turn 0.1 s later [SPEC section 4].

## Checks, limits and why

The validator `panel.evaluate` reads `panel.log` and the plan only [SPEC section 5]. Timed limits are from SPEC section 3, where each sits between the nearest accepted design and the nearest rejected one.

| Check | L | W | Limit | Why that limit |
|---|---|---|---|---|
| `build` | 1, 2 | 1 | exact | the compiler decides; no ELF, no run [SPEC section 5] |
| `host-tests` | 1, 2 | 1 | exact | raw values of the pure functions; weight 1, in-process forgeable [SPEC section 5] |
| `trusted-inputs` | 1, 2 | 1 | exact | SHA-256 manifest of the harness files before and after the build [docs/TRUSTED.md] |
| `run-completes` | 1, 2 | 1 | plan end, 50 s processor, 60 % busy | stamps, `END`, Renode's exit and the marker; processor budget [SPEC section 5; docs/TRUSTED.md] |
| `encoder` | 1, 2 | 3 | 500 ms (R1) | accepted 200 ms poll loop with 30 ms window 420 ms (16 % under), rejected 500 ms poll loop 1020 ms (104 % over) [SPEC section 3] |
| `step` | 1, 2 | 3 | 500 ms (R15) | same key bound, accepted `debounce_50ms` well under, rejected 500 ms loop at 1020 ms [SPEC section 3] |
| `status` | 1, 2 | 2 | 500 ms (R2) | same display bound, row 0 after every flow change [SPEC section 3] |
| `alarm` | 1 | 3 | 400 ms (R3) | accepted 100 ms poll loop 280 ms (30 % under), rejected 200 ms poll loop 480 ms (20 % over) [SPEC section 3] |
| `priority` | 1, 2 | 2/2 | 400 ms plant, 500 ms ack (R3, R6) | same alarm onset and ack bounds [SPEC section 3] |
| `onset` | 2 | 3 | 400 ms from raw crossing (R5) | includes the 100 ms duration; accepted 100 ms poll loop 280 ms, rejected 200 ms loop 480 ms [SPEC section 3] |
| `hysteresis` | 2 | 3 | exact (R7) | eight hovers, four off and four on, checked in the band [SPEC section 5] |
| `spike` | 2 | 2 | exact (R7) | accepted 80 ms window rejects the 70 ms worst spike (10 ms margin), rejected 20 ms (`min_duration_20`) raises 50..70 ms spikes and no window (`no_min_duration`) raises all [SPEC section 3] |
| `latch` | 2 | 3 | 500 ms after clear and ack (R8) | accepted 200 ms poll loop 420 ms (16 % under), rejected 500 ms loop 1020 ms (104 % over) [SPEC section 3] |
| `ack` | 2 | 3 | 500 ms after ack (R9) | same key/ack bound, accepted 200 ms loop with 30 ms window 420 ms [SPEC section 3] |
| `silence` | 2 | 3 | 500 ms mute, muted at 1.5 s (R10) | accepted 2.0 s timer looked at every 100 ms sounds at 2.1 s (25 % under 2.8 s), `silence_1800ms` at 1.8 s; rejected 0.5 s (`silence_short`) fails the 1.5 s test and no timer (`silence_never_resounds`) fails 2.8 s [SPEC section 3] |
| `resound` | 2 | 2 | buzzer ON in [1.5 s, 2.8 s] (R11) | same silence bound, nearest accepted alternative 26.1 % under the 2.8 s limit [SPEC section 5] |
| `buzzer` | 2 | 2 | edge spacing 75..125 % of half-period (R12) | half-periods 100, 250 and 500 ms, at least two edges in a one-priority stretch [SPEC section 3; `BUZZ_HALF`] |
| `lamp` | 2 | 1 | 500 ms (R13) | accepted 200 ms poll loop 420 ms (16 % under), rejected 500 ms loop 1020 ms (104 % over) [SPEC section 3] |

Key debounce is also inside these limits: the accepted 30 ms window exceeds the 20 ms longest key bounce by 33 % and `debounce_50ms` is accepted; `debounce_5ms` passes every seed on the 10 ms poll. No key debounce on an edge callback (`key_edge_nodeb`) fails every seed, and so does a 10 ms poll without key debounce (`key_poll_nodeb`), because one push press of every plan is closed for 10 ms, open for 10 ms and then settled [SPEC section 3; docs/SPEC-DELTA-mp14.md]. Level 1 sums to 16 points and level 2 to 35, each including `build` and `host-tests` at weight 1; the grader adds `trusted-inputs` at weight 1, so a report shows 17 and 36 [SPEC section 5; `WEIGHT`].

A run needs every trusted line to count: a missing `END`, `STAMP`, operator event, input edge or pump state line raises `panel.Void`, while a display write, buzzer edge or lamp edge the firmware owes and does not write is a FAIL [SPEC section 5; `parse`]. Completion requires the model's `STAMP` lines and `END`, Renode's exit and the finish marker, inside the 50 s processor budget, the 60 % busy limit at ten pace marks that count `n0`'s instructions, and a 240 s wall limit [docs/TRUSTED.md; docs/mp17-prediction.md]. The budget is 3.5 times the dearest accepted row of the mp16 matrix, 14.301 s at level 1 (`raw_irq@s2`) and 13.763 s at level 2 (`poll_5ms@s2`), rounded up from 3x to 50 s; the old 80 s was 5.6x and above five times [~/lab-runs/mp16mx]. Every accepted design sleeps, so the script sets the busy limit; an awake loop is stopped at the first mark and fails `run-completes`. The reset macro restarts from flash keeping RAM, the plant and the display content. Reference rows pass 17/17 at level 1 and 36/36 at level 2 [docs/MEASUREMENTS.md, `mp08-cal-l1`, `mp08-cal-l2`]. The untouched level 1 starter fails `host-tests` with 6 checks not run; the untouched level 2 starter passes 14/36 and fails `onset`, `hysteresis`, `spike`, `latch`, `ack`, `silence`, `resound`, `buzzer` and `lamp` [docs/MEASUREMENTS.md, `mp08-final-l1`, `mp08-starter-l2`].

## What the twin cannot see

Contrast, flicker and pixel timing of the display are not graded; a write is judged on the text the model holds. The buzzer's pitch is not graded; its on/off edges are. The operator's reaction time is drawn by the model and is not the participant's. Encoder detents are a mechanical detail: the statement counts quarter steps and the model drives them [SPEC section 1, section 9]. GPIO electrical bounce below the model's edges and real pump pressure dynamics are also not observable; values are drawn [SPEC section 9]. The host model does not model processor time, so the processor budget and the never-sleeping row are measured on Renode [SPEC section 5, section 9; docs/MEASUREMENTS.md].