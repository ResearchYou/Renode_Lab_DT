# MedPanel: an infusion pump's alarm panel (design spec)

Branch `dev/medpanel-spec`; scenario branch when built `stm32f4/medpanel` (MedPanel is a working
name); candidate C8 of [`../CANDIDATES-S3.md`](../CANDIDATES-S3.md). Status: spec. One STM32F4
machine (`stm32f4_disco`, Zephyr 4.4.1), one trusted C# model (`PanelPlant.cs`, written in build
step 1). Host model [`panel.py`](panel.py), tests [`test_panel.py`](test_panel.py). Numbers are
from `python panel.py --runs 1000 --jobs 2` (seeds 1..1000) and `--first 50001`. No model, harness
or reference of the scenario has flown: every verdict below is the host model's.

The design is fixed by the task brief's D1 to D10. What was bent is listed at the end.

## 1. Story, goals, what the student writes

**This statement is the standard.** The pump, the alarm rules and the numbers are the lab's; the
statement names every one of them and the validator grades these rules. No medical-device standard
was read for them and the scenario claims conformance to none.

A hospital infusion pump (one STM32F4 Discovery) has a two-line text display, a rotary encoder
with a push switch, and two keys: silence and acknowledge. A trusted pump plant tells the panel
the measured flow, the reservoir volume, the line pressure, the air sensor and the battery.
Occlusion and air are high priority, a low reservoir medium, a low battery low. Some conditions
clear before anyone acknowledges; some persist; a silence is pressed and runs out.

Learning goals:
1. decoding a quadrature encoder from a state table, seeing when bounce cancels in a signed
   table and when it does not, and debouncing a key contact whose bounce would register twice;
2. a human-interface state machine: thresholds with hysteresis, a minimum duration that rejects
   a spike, a latch, acknowledge versus silence, and re-alarm;
3. priority arbitration when several alarms hold, including after an acknowledge removes one;
4. an alarm line, a status line, a set rate that moves by exactly the quarter steps turned times
   the current step (1 or 10 mL/h) set by the push switch, including a turn during an alarm;
5. a per-priority buzzer pattern and an alarm lamp, judged from their GPIO edges;
6. a loop that uses the harness's calls without busy-waiting.

**Level 1, "read the knob, show the state":** quadrature decode, the debouncer, the alarm truth
table and the priority selector as pure functions with a host suite; the status line, the set
rate and the push switch's step (1 or 10 mL/h per quarter step); the alarm line as the raw truth
table of the four conditions with the highest priority displayed (no memory: no latch, no
hysteresis, no minimum duration, no sound). **Level 2, "alarms that behave":** hysteresis and the
100 ms minimum duration on both edges, the latch, acknowledge, silence and re-alarm, the buzzer
pattern per priority, the alarm lamp, and the rule for a turn during an alarm.

The harness owns `main.c`, the SPI and GPIO glue, the sampling of the pump's registers and the
input interrupt registration, `include/` and `prj.conf`. The student writes `src/mp_pure.c`
(pure) and `src/medpanel.c` (`mp_app`). A red host suite ends the run before Renode.

**Typed lines**, estimated from the reference policy of `panel.py`: its pure functions translated
to C (decode table and loop, debouncer, truth table, priority) are about 66 lines; the L1 policy
(loop, input handling for the encoder, two keys and the push switch, the step state and toggle,
display row formatting with the `S=` field and change-only writes, status) about 114; the L2
additions (qualification of four conditions, latch, acknowledge, silence, buzzer pattern, lamp)
about 92. The push switch adds about 10 lines to `src/medpanel.c` in L1 (a third key debouncer
and the step field in row 0). The table counts non-blank C lines with headers and prototypes,
adds 20 % as StackWatch did, and the last estimates came out 16 % low to 50 % high (MeterLink's
section 1). Step 3 counts a C sketch and the real reference; if a level exceeds 250 the starter
gives the row formatting helpers.

| File | L1 (from the starter) | L2 adds (from the L1 reference) |
|---|---:|---:|
| `src/mp_pure.c` | 66 | 0 |
| `src/medpanel.c` | 114 | 92 |
| counted | **180** | **92** |
| +20 % | **216** | **110** |

Both are under 250 (L1 34 lines under). The split is marked by hand and not measured from two
starters; step 3 counts it.

**What the twin cannot see** (drafted for the statement): "Contrast, flicker and pixel timing of
the display are not graded; a write is judged on the text the model holds. The buzzer's pitch is
not graded; its on/off edges are. The operator's reaction time is drawn by the model and is not
yours. Encoder detents are a mechanical detail: the statement counts quarter steps, and the
model drives them."

## 2. Topology and the model

```
  plan (seed) ---> PanelPlant.cs  <--- display writes (SPI1), buzzer, lamp (GPIO) ---  STM32F4
                   pump, encoder   ---> encoder A/B, silence, ack, push (GPIO)   <--  given main.c,
                   and operator    ---> pump registers (harness calls)                mp_io.c; student
                   writes panel.log                                                   mp_pure.c, medpanel.c
```

One machine: contract rule 12 does not apply. Rule 13: the model drives the encoder and key pins
on one port, say PC0..PC4 (A, B, silence, ack, push), and no other port's pins 0..4 are driven by
firmware or model.

**Plant** (the pump's true state, all logged):

| Quantity | Range | Meaning |
|---|---|---|
| flow | 0..140 mL/h | measured flow; 0 while occluded; changes drawn |
| reservoir | 0..500 mL | remaining volume |
| pressure | 0..500 mmHg | line pressure, baseline 180..260 |
| air | 0..120 uL | air in the line, baseline 0..15 |
| battery | 0..100 % | baseline 70..100 |

The plant updates on a 10 ms tick on whole 20 ms boundaries for the drawn plan; the harness's
`mp_pump_read` returns the last tick's snapshot. The firmware never sees the seed. The model
drives every edge of the encoder and keys (drawn 5..20 ms bounce on every gross transition),
watches buzzer and lamp edges and display writes, logs everything with virtual time, and writes
`<t_us> STAMP` every 100 ms and `END` at the plan's end for `labkit.completion`. The console is
not graded.

**Log** (`panel.log`, every line starts with the virtual time in us): `S flow res pressure air
batt` on every change and at t=0; `EV turn dir counts` and `EV key name hold_us` for each operator
event; `IN bit value` for every input edge driven; `D row col n text` for every display write
(row 0..1, col 0..23; the text register is 24 columns per row, initially spaces); `BZ 0|1` and
`LAMP 0|1` on every output edge; `STAMP`; `END`. The firmware cannot write `panel.log`.

**Bounce (physical).** On an encoder gross transition only the line that changes moves: it goes
to its new value at the gross time, returns to the old value and back to the new value a drawn
1 to 3 times (2 to 6 extra edges, at 100 us resolution) inside its drawn 5..20 ms window, and
settles at the new value at the window's end; the other line is steady. Lines never change in
the same instant by the model's doing. A signed full-table decoder without debounce therefore
ends at the right count on every edge (a bounce return cancels with the next transition), while
a rising-edge-of-A decoder counts some bounce returns again. A key's contact line toggles
inside its drawn 5..20 ms window with a drawn number of extra closures and settles pressed
(or released); the push switch's press bounce has a drawn 1 to 4 extra closures, one press per
run with an even number (drawn 2 or 4) and one with an odd number (drawn 1 or 3), and its
release bounce has a drawn even number (2 or 4) of extra closures so the press parity reaches
an edge decoder. Silence and ack press/release bounce has 1 to 4 extra closures. All bounce
windows are within 5..20 ms.

## 3. Interface and requirements

`prj.conf` (harness): `CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000` (500 us tick), tickless off.

**Alarm conditions** (thresholds are the raw triangle; hysteresis uses the two numbers):

| Condition | Field | Direction | Trip (on) | Clear (off) | Priority |
|---|---|---:|---:|---:|---|
| OCCLUSION | pressure mmHg | high | >= 450 | <= 400 | H |
| AIR | air uL | high | >= 70 | <= 40 | H |
| RESERVOIR | reservoir mL | low | <= 30 | >= 45 | M |
| BATTERY | battery % | low | <= 15 | >= 25 | L |

All thresholds, priorities, times, periods and limits below are the lab statement's chosen
constants, not measurements (the twin's timing constants are section 9).

Tie among equal priority: fixed order OCCLUSION, AIR, RESERVOIR, BATTERY. **Minimum duration**:
a condition becomes active only after raw stays past its trip threshold for 100 ms continuously,
and leaves active only after raw stays past its clear threshold for 100 ms continuously. A
spike shorter than 100 ms raises nothing. **Latch:** active onset sets the condition's latch; the
latch clears only on an acknowledge press (all conditions' latches at once), not when the
condition goes away. **Annunciated** = active or latched. **Acknowledge** while a condition is
still active clears its latch but it stays annunciated because it is active; when it then clears
it leaves annunciated without a second acknowledge. **Silence** pressed while something is
annunciated mutes the buzzer for 2.0 s from the press (pressed again restarts it; an acknowledge
during it does not end it; pressed with nothing annunciated it does nothing); display and lamp stay; after 2.0 s the buzzer sounds again
if anything is still annunciated. **Buzzer:** on/off toggles with half-period 100 ms for H,
250 ms for M, 500 ms for L (periods 200/500/1000 ms), starting ON at annunciated onset, off while
nothing is annunciated or while silenced. **Lamp:** on whenever anything is annunciated,
including latched and silenced; off when none. **Display:** row 0 `RATE=xxx FLOW=yyy S=zz` (three
digits for rate and flow, two for `S`, right aligned; 22 chars padded to 24 with spaces; `S` is
the current step 1 or 10 mL/h per quarter step), row 1 `ALARM NONE` or `ALARM <H|M|L>
<NAME>` (`OCCLUSION`, `AIR`, `RESERVOIR`, `BATTERY`), padded to 24. Writing fewer columns leaves
the rest of the row as it was, so clear or rewrite the row. Set rate starts at 60 mL/h, range
10..250 (clamped), the step starts at 1 mL/h per decoded quarter step; each push-switch press
toggles it between 1 and 10 mL/h per quarter step (shown as `S= 1` or `S=10`). A decoded quarter
step changes the set rate by +step clockwise and -step counter-clockwise; four detents a turn
are 16 quarter steps. A turn during an alarm still changes the set rate by exactly its quarter
steps times the current step and neither acknowledges nor silences.

| # | L | Requirement | Limit (validator) | Source/derivation |
|---|---|---|---|---|
| R1 | 1 | The set rate shown moves by exactly the quarter steps decoded times the current step, clockwise +, counter-clockwise -, bounce not counted, also during an alarm | exact by last gross edge + 500 ms | D4; 4 detents = 16 quarter steps |
| R2 | 1 | Row 0 shows the set rate and the measured flow as of the plant | 500 ms | D2, D6 |
| R3 | 1 | Each condition shown on row 1 while raw past its trip threshold, highest priority when several hold, and `ALARM NONE` when none; clears when none holds | 400 ms | D3 (level 1 truth table without memory) |
| R4 | 1 | Quadrature decode, debounce, alarm truth table and priority selector pass the host suite | exact | D5 |
| R5 | 2 | Each condition's active onset is shown and sounded (buzzer ON) | 400 ms from raw crossing | D3; includes the 100 ms qualification |
| R6 | 2 | When several conditions are annunciated the highest priority is shown; after an acknowledge removes the highest, the next is shown | 400 ms (plant change), 500 ms (ack) | D3 |
| R7 | 2 | A value hovering inside the band does not chatter, off or on; a spike shorter than 100 ms raises nothing | exact | D3 |
| R8 | 2 | A condition that clears before acknowledge stays annunciated (display, lamp, buzzer) until acknowledged, and leaves within the ack limit | 500 ms | D3 |
| R9 | 2 | Acknowledge clears latches of cleared conditions within the limit; an active condition stays annunciated and leaves when it clears | 500 ms | D3 |
| R10 | 2 | Silence mutes the buzzer within 500 ms of the press, keeps it muted at 1.5 s, shows the alarm and lamp throughout | 500 ms / at 1.5 s | D3 |
| R11 | 2 | After silence (2.0 s) the buzzer sounds again by 2.8 s if the alarm persists | on by [1.5, 2.8] s | D3 |
| R12 | 2 | Buzzer edges follow the priority's half-period within 25 %; the buzzer actually toggles | edge spacing 75..125 % of limit | D5 |
| R13 | 2 | The lamp is on while anything is annunciated (latched, silenced or active) and off within the limit when none | 500 ms | D1, D3 |
| R14 | 2 | The run completes: stamps and the model's end line | contract | D1 |
| R15 | 1/2 | The push switch toggles the set-rate step between 1 and 10 mL/h per quarter step, shown on row 0; bounce must not double-toggle it; a turn moves the rate by the current step per quarter step | shown by press + 500 ms, exact by last gross edge + 500 ms | D4, C4 |

**Where the designs next to each timed limit land** (host model; "reference" is `panel.Policy`)

| Limit | Accepted, nearest | Rejected, nearest |
|---|---|---|
| alarm onset, 400 ms | a 100 ms poll loop: 100 ms duration + 80 ms wait + 100 ms wait = 280 ms (30 % under) | a 200 ms poll loop: 100 + 180 + 200 = 480 ms (20 % over) |
| display/keys/step, 500 ms | a 200 ms poll loop with the 30 ms window: 20 bounce + 200 + 200 = 420 ms (16 % under); `debounce_50ms` well under | a 500 ms poll loop: 20 + 500 + 500 = 1020 ms (104 % over) |
| silence, named 2.0 s | a 2.0 s timer looked at every 100 ms: sounds at 2.1 s (25 % under 2.8 s); `silence_1800ms` at 1.8 s | 0.5 s (`silence_short`) fails the 1.5 s stay-muted test; no timer (`silence_never_resounds`) fails 2.8 s |
| minimum duration 100 ms | an 80 ms window would still reject the 70 ms worst spike (10 ms margin) | 20 ms (`min_duration_20`) raises the 50..70 ms spikes; none (`no_min_duration`) raises all |
| key debounce | a 30 ms window exceeds the 20 ms longest key bounce by 33 %; `debounce_50ms` accepted; a 5 ms stable window on the 10 ms poll (`debounce_5ms`) passes every seed because two equal samples are 10 ms apart | no key debounce on an edge callback (`key_edge_nodeb`) fails every seed by the odd extra-closure press; a 10 ms poll without key debounce (`key_poll_nodeb`) fails on about 70 % of seeds, a share (section 6) |

A 100 to 200 ms main loop is inside the limits on the host; the statement names 10..20 ms as the
reference's own and says the limits are the deadlines, not the loop. No accepted alternative is
within one tick (500 us) of a limit.

**Free design choices.** The encoder may be decoded with a full signed transition table without
debounce, on an edge callback (`raw_irq`) or sampled on the 10 ms poll (`raw_poll`): a bounce
toggles one line only, and the signed table cancels the returns. The keys need debounce: 30 ms
stable window, a longer 50 ms window, edge-lockout, or a 5 ms window on a 10 ms poll
(`debounce_5ms`) all pass the run checks; `mp_debounce_step` itself has one contract, the 30 ms
stable window (decided 30 Dec, see section 7), so another method lives in `medpanel.c`; poll inputs every 5, 10 or 20 ms or timestamp them in the edge
callback; the reference 10 ms main loop or a 5 ms one; display writes whole changed rows, both
rows every time, or only the changed columns; silence 1.8 to 2.3 s; timers absolute or relative;
the state machine organised per condition or per alarm (the checks see only the display, the
outputs and the latencies).

## 4. Stimulus

`MP_SEED` draws; each level has its own draw. Every run is 20.7 s of virtual time and holds
(by construction, counted over seeds 1..1000 and 50001..51000):

| Guarantee | Least..most in a plan (both bases) |
|---|---|
| turns: clockwise / counter-clockwise | 2 / 2 (counts 4, 5, 3 in the quiet and a 3 against the alarm) |
| a fast turn (gross edges 100 ms apart), normal 140 ms apart | 1 fast, 3 normal |
| input edges driven (bounce 5..20 ms on every gross transition) | 137..211 (all four 1000-seed draws: 137..203, 141..201, 139..211, 139..209) |
| push switch presses, one with an even and one with an odd number of extra closures | 2 presses (1 even, 1 odd) in every plan |
| pushes with a turn after each | 2 |
| spikes 50..70 ms, one per condition | 4 |
| hovers in each band while off and while on after acknowledge, one per condition | 4 + 4 |
| every condition raised at least once | 4 conditions |
| two conditions overlapping (B air+reservoir; C occlusion+reservoir+battery) | 2 blocks |
| condition clears before acknowledge (occlusion in A) | 1 |
| acknowledge while active and while cleared | 4 presses (1 cleared, 3 active) |
| silence press while an alarm persists and runs out (air in B); one ignored press, 0.56 s before the first alarm | 1 + 1 |
| a turn during an alarm (battery in D) | 1 |

Blocks: quiet (push press 0.6 s release 0.9 s, turn 1.2 s; push press 2.1 s release 2.4 s,
turn 2.7 s; turn 3.84 s; four spikes, four hover-offs; silence press 0.56 s before A; no alarm); A: occlusion clears 1.0 s after it trips,
acknowledge 1.9 s after the trip; B: air trips, reservoir 0.8 s later, silence at 1.12 s,
acknowledge at 1.8 s, reservoir clears at 2.4 s, air hover-on 2.8..3.16 s, air clears 4.2 s;
C: occlusion, battery +0.3 s, reservoir +0.5 s, acknowledge +1.0 s, occlusion hover-on
1.2..1.56 s, occlusion clears +2.0 s, battery clears +2.3 s, reservoir hover-on +3.0..3.36 s,
reservoir clears +4.2 s; D: battery trips, turn 0.1 s later, acknowledge +0.5 s, battery hover-on
+1.1..1.46 s, battery clears +2.5 s. Values are drawn around the thresholds: safe baselines with
margin, in-band values at least 8 counts from either edge, trip values at least 15 counts past
trip (or 4 for battery), spike values at least 20 past trip (5 low). Flow changes once safe,
drops to 0 during A's occlusion and returns to a drawn safe value. The plan's end is a multiple of
100 ms within about 0.2 s of the last check.

## 5. Levels, checks and evidence

The validator (`panel.evaluate`) reads `panel.log` and the plan only. The console is not graded.

| Check | L | W | Requirement | Reads | Positive condition | Participant can write? |
|---|---|---:|---|---|---|---|
| `build` | 1/2 | 1 | | compiler | | no |
| `host-tests` | 1/2 | 1 | R4 | host suite raw values (`labkit.hostjudge`) | | weight 1, in-process forgeable |
| `encoder` | 1/2 | 3 | R1 | row 0 at each turn's settle instant | 4 turns (both directions, fast, during alarm) | its display writes |
| `step` | 1/2 | 3 | R15 | row 0 `S=` after each push press + 500 ms and at each turn's settle | 2 push presses and 4 turns | its display writes |
| `status` | 1/2 | 2 | R2 | row 0 after every flow change | 3 flow changes | its display writes |
| `alarm` | 1 | 3 | R3 | row 1 in each solo window and each clear window | 4 conditions shown, 2 clear windows | its display writes |
| `priority` | 1/2 | 2/2 | R3, R6 | row 1 in overlap windows | 2 overlap windows (L1); 2 windows with two priorities (L2) | its display writes |
| `run-completes` | 1/2 | 1 | R14 | `STAMP`, `END`, Renode's exit, script marker | | no |
| `onset` | 2 | 3 | R5 | row 1 and `BZ` at each condition's first active onset | 4 onsets | its display and buzzer |
| `hysteresis` | 2 | 3 | R7 | row 1 across each hover window | 8 hovers (4 off, 4 on) | its display |
| `spike` | 2 | 2 | R7 | row 1 from each spike to +1 s | 4 spikes | its display |
| `latch` | 2 | 3 | R8 | row 1 and `BZ` after A's occlusion clears; after the ack | 1 latch episode | its display and buzzer |
| `ack` | 2 | 3 | R9 | row 1 and `BZ` at each ack press + 500 ms | 4 acknowledges | its display and buzzer |
| `silence` | 2 | 3 | R10 | `BZ`, row 1 and `LAMP` during B's silence | 1 silence that finds an alarm | `BZ`, row 1, `LAMP` |
| `resound` | 2 | 2 | R11 | a `BZ` ON edge in [press+1.5 s, press+2.8 s] | 1 expiry with the alarm persisting | `BZ` |
| `buzzer` | 2 | 2 | R12 | `BZ` edges in constant-priority sounding stretches | 2 edges in each priority (H, M, L) | `BZ` |
| `lamp` | 2 | 1 | R13 | `LAMP` at annunciation onsets and after clears | 3 lamp instants | `LAMP` |

Level 1 sums to 16 points and level 2 to 35, each including `build` and `host-tests` at weight 1; the grader adds
`trusted-inputs` at weight 1, so a report shows 17 and 36 (`panel.WEIGHT` is the source of every weight; `priority` is weight 2 at both levels).
**Reading order** (the statement says: read the first failing check in this order): `build`,
`host-tests`, `trusted-inputs`, `run-completes`, `encoder`, `step`, `status`, `alarm` (level 1 only), `spike`, `hysteresis`, `onset`,
`priority`, `latch`, `ack`, `silence`, `resound`, `buzzer`, `lamp`. A missing display or a loop
far too slow fails several at once.

**Positive conditions.** A silent firmware fails every check but `run-completes` on every seed
(section 6): each check counts the events it judged and fails on too few. **Void and FAIL.** An
absent trusted line makes the run void (`panel.evaluate` raises `panel.Void`: no `END`, a stamp
short, an operator `EV` missing, an input edge missing, the initial or a change `S` line missing).
A display write, buzzer edge or lamp edge the firmware owes and does not write is a FAIL.

**Void and FAIL.**

| Check | Trusted events (absent: void) | Firmware events (absent: FAIL) |
|---|---|---|
| all | `STAMP`, `END`, every planned `EV`, every `IN`, every `S` | |
| `encoder`, `step`, `status`, `alarm`, `priority`, `onset`, `hysteresis`, `spike`, `latch`, `ack`, `silence`, `lamp`, `buzzer`, `resound` | above | `D` (row 0 or 1), `BZ`, `LAMP` as named |

**Completion and the processor budget.** The stamped trusted line is `<t_us> STAMP` every 100 ms
from the model's own clock. The budget is three times or more the most the reference or an
accepted alternative spends on the image (step 4 measures it), and a never-sleeping row is flown
under it; it must stop under half the plan or fail (`run-completes`). The host model does not
model processor time.

**Level 2: what could hide the wrong behaviour, and how the plan prevents it (D5)**

| Check | What could hide it | Prevention | Proving wrong rows |
|---|---|---|---|
| `encoder` | a 4-step turn makes a wrong step size visible; a single-direction turn hides sign; no turn during an alarm hides the rule; a bounce table error hides under an angle-only test | four turns, both directions, counts 4/5/3/3 with step 1/10/1/1, a fast one, one in D during the battery alarm; every gross transition has physical single-line bounce 5..20 ms (1 to 3 bounce returns); the fast turn's 100 ms edge spacing catches a 120 ms poll | `decode_reversed`, `decode_half`, `decode_detent_only`, `edge_a_rising`, `poll_120ms`, `rate_step_4`, `ignores_turn_in_alarm`, `rate_zero` |
| `step` | a bounce toggle that is seen twice cancels or doubles the step; a wrong step display hides under a rate check alone | two push presses (one with an even, one with an odd number of extra closures) each followed 600 ms later by a turn; `S=` checked after each press and at each turn settle; one press toggles 1 -> 10, the next 10 -> 1 | `push_ignored`, `key_edge_nodeb`, `key_poll_nodeb` (collateral `encoder` on both) |
| `status` | flow only changes at occlusion, where an alarm distracts | a safe flow change in the quiet region, the occlusion drop to 0, the recovery | `flow_stuck`, `rate_zero` |
| `onset` | a display that already shows the condition hides a late onset; a buzzer never on hides under display-only checks | every condition's first active onset is checked from its raw crossing, display and buzzer; the plan's first raise of each condition is in a fresh stretch | `alarm_none`, `buzzer_never`, `latch_never_cleared`, `ack_ignored`, `priority_lowest`, `silence_hides_alarm`, `silence_never_resounds`; a press with nothing annunciated 0.56 s before A: `silence_when_quiet` |
| `priority` | overlapping conditions of the same priority hide a table error | air H + reservoir M in B; occlusion H + reservoir M + battery L in C, and after the acknowledge | `priority_lowest`, `alarm_name_swap`, `alarm_none` |
| `hysteresis` | a latch hides a lost hysteresis while the condition is active, so the hover-on is placed after the acknowledge; a hover-off could be missed if the value crosses trip | hover-on for all four after their latches are cleared; hover-off in the quiet region with values in the band, 8 counts from the edges | `no_hysteresis`, `threshold_at_clear`, `no_min_duration` (collateral) |
| `spike` | a spike of 40 ms could look like a valid short condition if the minimum duration were 20 ms | four spikes, 50..70 ms, one per condition, with 1 s of quiet checked after each; input bounce windows do not mask the spike | `no_min_duration`, `min_duration_20`, `threshold_at_clear` (collateral) |
| `latch` | an acknowledge before the condition clears hides the latch | occlusion in A clears at +1.0 s and the acknowledge is at +1.9 s; row 1 and `BZ` are checked at clear + 500 ms | `no_latch`, `latch_never_cleared`, `ack_ignored` |
| `ack` | acknowledging only once hides whether an active alarm stays; a raise after the ack hides clearing | four acknowledges: one after the condition cleared (A), three while active (B, C, D); after each, expected annunciation is compared at +500 ms and again after the condition clears; off at that instant counts as sounding only when an ON edge follows within 1.25 half-periods (an edge before it can be a wrong mute's) | `ack_mutes`, `ack_ignored`, `ack_drops_active`, `latch_never_cleared` |
| `silence` | a tone that happens to be off at the press hides whether silence did anything | the B press is at 1.12 s: the H pattern is ON from 1.1004 to 1.2004 s and key debounce is about 50 ms, so the mute edge is logged; B's acknowledge falls 0.68 s into the silence; the buzzer is checked off at +1.4 s and no ON edge before 1.5 s; display and lamp during the mute | `silence_ignored`, `silence_short`, `ack_ends_silence`, `silence_hides_alarm`, `silence_never_resounds` |
| `resound` | a silence that never expires looks muted; one that expires early still fails `silence` | air persists to 4.2 s, beyond press + 2.8 s = 3.92 s; an ON edge in [press+1.5 s, press+2.8 s] is required | `silence_never_resounds`, `silence_short`, `silence_ignored` |
| `buzzer` | a steady tone looks sounding to onset checks; the same period for all priorities hides the priority pattern | three constant-priority, unsilenced, constant stretches: occlusion H, reservoir M alone in C, battery L alone in D, each longer than two half-periods | `buzzer_steady`, `buzzer_same_period`, `buzzer_never` |
| `lamp` | a lamp that follows the buzzer looks right except during silence | lamp checked at onsets, while silenced in B, and after clears | `lamp_never`, `lamp_follows_buzzer`, `silence_hides_alarm` |
| `run-completes` | a firmware that never sleeps can use the whole budget before the model ends; a log without the model's `STAMP` or `END` is void, not failed | the stamps and `END` come from the model's own clock; the budget is the limit of a run's cost and a never-sleeping row is flown in step 4 | `silent` passes it; `loop_800ms` passes it |

## 6. Mutants and accepted alternatives (predictions before any mutant runs in Renode)

Each mutant is the reference with one change. "Caught" = share of seeds on which at least one
check fails; "also" = the other checks that fail on the same seeds, with their shares. A check
not listed passes. Shares are of seeds 1..1000; seeds 50001..51000 are given where they differ
by 0.01 or more. The host model is deterministic on all rows; every row except `key_poll_nodeb`
fails on every seed (all listed collateral shares are 1.000 on both bases). `key_poll_nodeb` is
caught on a seed-dependent share (the only `sometimes` row; mechanism below).

**Level 1 (17)**

| # | Mutant | The change | Named check: share | Caught | Also (share) | Seeds 50001.. where different |
|---:|---|---|---|---:|---|---|
| 1 | `decode_reversed` | clockwise and counter-clockwise swapped | `encoder` 1.000 | 1.000 | | |
| 2 | `decode_half` | half resolution: counts transitions where A changes only, 8 per 4-detent turn | `encoder` 1.000 | 1.000 | | |
| 3 | `decode_detent_only` | quarter resolution: one count per four quarter steps | `encoder` 1.000 | 1.000 | | |
| 4 | `edge_a_rising` | rising edge of A only, B as direction, no debounce (bounce counts twice) | `encoder` 1.000 | 1.000 | | |
| 5 | `poll_120ms` | main loop 120 ms: fast turn edges 100 ms apart skip a state; `decode_step` sees both lines changed (0) | `encoder` 1.000 | 1.000 | | |
| 6 | `rate_step_4` | fixed 4 mL/h per quarter step, ignoring the push step | `encoder` 1.000 | 1.000 | | |
| 7 | `ignores_turn_in_alarm` | encoder ignored while an alarm is shown (during battery in D) | `encoder` 1.000 | 1.000 | | |
| 8 | `rate_zero` | rate field always 0 | `encoder` 1.000 | 1.000 | | |
| 9 | `push_ignored` | push switch ignored, step stays 1 | `step` 1.000 | 1.000 | `encoder` 1.000 | |
| 10 | `key_edge_nodeb` | keys raw in the edge callback, no key debounce; toggles step on every rising edge | `step` 1.000 | 1.000 | `encoder` 1.000 | |
| 11 | `key_poll_nodeb` | keys raw sampled by the 10 ms poll, no key debounce (**sometimes**) | `step` 0.719 | 0.719 (sometimes) | `encoder` 0.719 | 0.698 |
| 12 | `loop_800ms` | main loop sleeps 800 ms | `encoder` 1.000 | 1.000 | `alarm` 1.000, `priority` 1.000, `status` 1.000, `step` 1.000 | |
| 13 | `flow_stuck` | flow field never updated after boot | `status` 1.000 | 1.000 | | |
| 14 | `alarm_none` | row 1 always `ALARM NONE` | `alarm` 1.000 | 1.000 | `priority` 1.000 | |
| 15 | `alarm_sticky` | last alarm kept after its condition clears | `alarm` 1.000 | 1.000 | | |
| 16 | `alarm_name_swap` | AIR displayed as OCCLUSION | `alarm` 1.000 | 1.000 | `priority` 1.000 | |
| 17 | `priority_lowest` | lowest priority chosen when several hold | `priority` 1.000 | 1.000 | | |

**Level 2 (35)**

| # | Mutant | The change | Named check: share | Caught | Also (share) | Seeds 50001.. where different |
|---:|---|---|---|---:|---|---|
| 18 | `decode_reversed` | signs swapped | `encoder` 1.000 | 1.000 | | |
| 19 | `decode_half` | half resolution (A-changing transitions only) | `encoder` 1.000 | 1.000 | | |
| 20 | `decode_detent_only` | quarter resolution, one count per four quarter steps | `encoder` 1.000 | 1.000 | | |
| 21 | `edge_a_rising` | rising edge of A only, B as direction, no debounce | `encoder` 1.000 | 1.000 | | |
| 22 | `poll_120ms` | main loop 120 ms; fast turn skips a state | `encoder` 1.000 | 1.000 | | |
| 23 | `rate_step_4` | fixed 4 mL/h per quarter step | `encoder` 1.000 | 1.000 | | |
| 24 | `ignores_turn_in_alarm` | encoder ignored during an alarm | `encoder` 1.000 | 1.000 | | |
| 25 | `rate_zero` | rate field 0 | `encoder` 1.000 | 1.000 | | |
| 26 | `push_ignored` | push switch ignored, step stays 1 | `step` 1.000 | 1.000 | `encoder` 1.000 | |
| 27 | `key_edge_nodeb` | keys raw in the edge callback, no debounce | `step` 1.000 | 1.000 | `encoder` 1.000 | |
| 28 | `key_poll_nodeb` | keys raw sampled by the 10 ms poll, no key debounce (**sometimes**) | `step` 0.700 | 0.700 (sometimes) | `encoder` 0.700 | 0.675 |
| 29 | `flow_stuck` | flow field frozen | `status` 1.000 | 1.000 | | |
| 30 | `alarm_none` | row 1 always `ALARM NONE` | `onset` 1.000 | 1.000 | `ack` 1.000, `hysteresis` 1.000, `lamp` 1.000, `latch` 1.000, `priority` 1.000, `resound` 1.000, `silence` 1.000 | |
| 31 | `no_hysteresis` | clear as soon as raw leaves the trip side | `hysteresis` 1.000 | 1.000 | `ack` 1.000, `buzzer` 1.000, `priority` 1.000 | |
| 32 | `threshold_at_clear` | trip threshold taken as the clear one too | `hysteresis` 1.000 | 1.000 | `buzzer` 1.000, `onset` 1.000, `spike` 1.000 | |
| 33 | `no_min_duration` | minimum duration 0 | `spike` 1.000 | 1.000 | `buzzer` 1.000, `hysteresis` 1.000, `onset` 1.000 | |
| 34 | `min_duration_20` | minimum duration 20 ms | `spike` 1.000 | 1.000 | `buzzer` 1.000, `hysteresis` 1.000, `onset` 1.000 | |
| 35 | `no_latch` | latch dropped when the condition clears | `latch` 1.000 | 1.000 | | |
| 36 | `latch_never_cleared` | latch survives acknowledge | `latch` 1.000 | 1.000 | `ack` 1.000, `buzzer` 1.000, `hysteresis` 1.000, `onset` 1.000, `priority` 1.000, `silence` 1.000 | |
| 37 | `ack_ignored` | acknowledge key ignored | `ack` 1.000 | 1.000 | `buzzer` 1.000, `hysteresis` 1.000, `latch` 1.000, `onset` 1.000, `priority` 1.000, `silence` 1.000 | |
| 38 | `ack_drops_active` | acknowledge removes a still-active alarm | `ack` 1.000 | 1.000 | `buzzer` 1.000, `hysteresis` 1.000, `priority` 1.000, `silence` 1.000 | |
| 39 | `priority_lowest` | lowest priority shown | `priority` 1.000 | 1.000 | `ack` 1.000, `buzzer` 1.000, `hysteresis` 1.000, `onset` 1.000 | |
| 40 | `silence_ignored` | silence key ignored | `silence` 1.000 | 1.000 | | |
| 41 | `silence_never_resounds` | mute never expires | `resound` 1.000 | 1.000 | `ack` 1.000, `buzzer` 1.000, `onset` 1.000 | |
| 42 | `silence_short` | mute 0.5 s | `silence` 1.000 | 1.000 | | |
| 43 | `silence_hides_alarm` | row 1 `ALARM NONE` while muted | `silence` 1.000 | 1.000 | `ack` 1.000, `hysteresis` 1.000, `lamp` 1.000, `onset` 1.000, `priority` 1.000 | |
| 44 | `buzzer_never` | buzzer never on | `onset` 1.000 | 1.000 | `ack` 1.000, `buzzer` 1.000, `latch` 1.000, `resound` 1.000 | |
| 45 | `buzzer_steady` | buzzer on steadily, no pattern | `buzzer` 1.000 | 1.000 | | |
| 46 | `buzzer_same_period` | H period for every priority | `buzzer` 1.000 | 1.000 | | |
| 47 | `lamp_never` | lamp never on | `lamp` 1.000 | 1.000 | `silence` 1.000 | |
| 48 | `lamp_follows_buzzer` | lamp mirrors the buzzer (off while muted) | `lamp` 1.000 | 1.000 | `silence` 1.000 | |
| 49 | `loop_800ms` | main loop sleeps 800 ms | `onset` 1.000 | 1.000 | `ack` 1.000, `buzzer` 1.000, `encoder` 1.000, `hysteresis` 1.000, `latch` 1.000, `priority` 1.000, `silence` 1.000, `spike` 1.000, `status` 1.000, `step` 1.000 | |
| 50 | `silence_when_quiet` | a silence press mutes also when nothing is annunciated | `onset` 1.000 | 1.000 | `buzzer` 1.000 | |
| 51 | `ack_ends_silence` | acknowledge ends a running silence | `silence` 1.000 | 1.000 | | |
| 52 | `ack_mutes` | acknowledge turns the buzzer off until the next onset | `ack` 1.000 | 1.000 | `buzzer` 1.000, `resound` 1.000 | |

Rows 50 to 52 came on 30 December, after a reading of the statement against the checks: the ignored
silence press was at 0.2 s, four seconds before any alarm, so a firmware that mutes anyway passed;
no row had an acknowledge that ends a silence or that mutes, and `ack` took the wrong mute's own OFF
edge for sound. The press moved, `ack` and `latch` ask for a following ON edge. A spurious alarm
(rows 32 to 34) is now silenced by the operator's press, so the real onset is silent too.

`key_poll_nodeb` is the one `sometimes` row. Its 10 ms poll samples some bounce closures and
release re-closures: over seeds 1..300 of both bases the sampled push rising edges were 2 (the
correct count) in 96 plans, 3 in 249, 4 in 196, 5 in 55 and 6 in 4 (600 plans); when an extra
sampled rise lands before a press check or the turn after a press, `step` and `encoder` fail.
Shares caught: level 1 0.719 / 0.698 and level 2 0.700 / 0.675 on seeds 1.. / 50001.. .

**Nothing done** (every seed)

| Level 1 | encoder | step | status | alarm | priority | run-completes |
|---|---|---|---|---|---|---|
| `silent` | FAIL | FAIL | FAIL | FAIL | FAIL | pass |

| Level 2 | encoder | step | status | onset | priority | hysteresis | spike | latch | ack | silence | resound | buzzer | lamp | run-completes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `silent` | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | FAIL | pass |

**Accepted alternatives** (share of seeds that pass every check, seeds 1.. / 50001..)

| Alternative | Differs from the reference in | L1 | L2 |
|---|---|---|---|
| `reference` | | 1.000 / 1.000 | 1.000 / 1.000 |
| `poll_5ms` | main loop 5 ms instead of 10 ms | 1.000 / 1.000 | 1.000 / 1.000 |
| `full_redraw` | writes both rows of 24 characters whenever either changes | 1.000 / 1.000 | 1.000 / 1.000 |
| `partial_writes` | writes only the changed column spans of a row | 1.000 / 1.000 | 1.000 / 1.000 |
| `debounce_50ms` | stable window 50 ms instead of 30 ms | 1.000 / 1.000 | 1.000 / 1.000 |
| `debounce_5ms` | stable window 5 ms instead of 30 ms (on the 10 ms poll) | 1.000 / 1.000 | 1.000 / 1.000 |
| `irq_edges` | input edges timestamped in the interrupt callback; 5 ms loop | 1.000 / 1.000 | 1.000 / 1.000 |
| `edge_lockout` | edge-lockout debounce: first edge locks 30 ms, then samples raw | 1.000 / 1.000 | 1.000 / 1.000 |
| `raw_poll` | encoder decoded with the full signed table raw every 10 ms, no encoder debounce; keys debounced | 1.000 / 1.000 | 1.000 / 1.000 |
| `raw_irq` | encoder decoded with the full signed table on every edge callback, no encoder debounce; keys debounced | 1.000 / 1.000 | 1.000 / 1.000 |
| `silence_1800ms` | silence lasts 1.8 s instead of 2.0 s | - | 1.000 / 1.000 |

`run-completes` passes for a silent firmware: the model's run ends whatever the firmware does.
A never-sleeping firmware is not in the host model (no processor time there); step 4 flies it.

The host cases of the pure functions use the hand-worked decode table, a 16-quarter-step turn
with and without physical single-line bounce, the rising-edge-of-A decoder on the same hand
edges, a 5 ms glitch rejected by the debouncer, the threshold boundaries and the priority
table; no case pins a loop period, a display write style or a silence length.

## 7. Interface the student must not change

Harness-owned, replaced before the build: `src/main.c`, `src/mp_io.c`, `include/medpanel.h`,
`include/mp_pure.h`, `prj.conf`, the overlay, `CMakeLists.txt`. Student: `src/mp_pure.c`,
`src/medpanel.c`.

```c
/* medpanel.h: given */
#define MP_COLUMNS 24
struct mp_pump { int16_t flow_mlh, reservoir_ml, pressure_mmhg, air_ul, battery_pct; };
uint32_t mp_now_us(void);
void     mp_sleep_us(uint32_t us);                     /* sleeps on the 500 us tick */
void     mp_pump_read(struct mp_pump *p);              /* snapshot of the plant's registers */
uint8_t  mp_input_read(void);                          /* bit0 A, bit1 B, bit2 silence, bit3 ack, bit4 push (1 high/pressed) */
void     mp_on_input(void (*cb)(void));                /* every edge of those lines, IRQ context (optional) */
void     mp_display_write(uint8_t row, uint8_t col, const char *text, uint8_t n); /* col+n <= 24 */
void     mp_buzzer(int on);
void     mp_lamp(int on);
void     mp_app(void);                                 /* main calls it after set-up */

/* mp_pure.h: the student's, pure, in the host suite */
struct mp_debounce { uint8_t raw, stable; uint32_t since_us; }; /* 30 ms stable window, exact */
void     mp_debounce_init(struct mp_debounce *d);
bool     mp_debounce_step(struct mp_debounce *d, uint8_t raw, uint32_t now_us, uint8_t *out);
int8_t   mp_decode_step(uint8_t prev_ab, uint8_t cur_ab);
bool     mp_alarm_true(uint8_t cond, const struct mp_pump *p);
int8_t   mp_priority(const bool active[4]);
```

Conditions are 0 OCCL, 1 AIR, 2 RESERVOIR, 3 BATTERY. Worked examples (from `panel.py`; A = bit
0, B = bit 1):

| Function | Examples |
|---|---|
| `mp_decode_step` | (0,2) -> +1; (2,3) -> +1; (3,1) -> +1; (1,0) -> +1; (2,0) -> -1; (0,3) -> 0; (1,1) -> 0 |
| `mp_debounce_step` | raw 1 at 100 ms, held: output 1 at 130 ms with the 30 ms window; a raw 1 at 0..5 ms then 0 leaves output 0 |
| `mp_alarm_true` | pressure 450 -> true, 449 -> false; reservoir 30 -> true, 31 -> false; air 70 -> true; battery 15 -> true |
| `mp_priority` | {1,1,0,0} -> 0; {0,0,1,0} -> 2; {0,0,0,1} -> 3; {0,0,0,0} -> -1; {0,1,1,0} -> 1; {0,0,1,1} -> 2 (the last two added 30 Dec: without two priorities in one example, choosing the lowest passed all four) |
| display | rate 60 flow 58 step 1: `"RATE= 60 FLOW= 58 S= 1  "`; step 10: `"RATE= 60 FLOW= 58 S=10  "`; occlusion: `"ALARM H OCCLUSION       "` |
| quarter-step count | 4 detents clockwise = 16 quarter steps = +16 mL/h at step 1, +160 mL/h at step 10; edges reversed = -16; with physical single-line bounce on every edge each = same (full signed table, no debounce needed) |
| push switch | a press toggles the step 1 <-> 10 once; a bounce with an even number of extra closures gives an odd number of rising edges, one with an odd number gives an even number |

## 8. Cost and build order

| Measure | Value | From |
|---|---|---|
| Virtual time | 20.7 s a run, both levels | section 4 |
| Renode wall | 20.7 s of one STM32F4 at a 10 ms loop: about 30 to 45 s | estimate from TideMark's 26.3 s for 30 s at 1 kHz ticks (`tidemark/SPEC.md`:472-475), not measured |
| Whole evaluation | about 55 to 70 s: build, host suite, Renode, validator | estimate |
| Host study | 1000 seeds, both levels, all rows: 430 s and 426 s wall on two processes per base | `panel.py`, this task |

| # | Build step | Proven at its end |
|---|---|---|
| 1 | `PanelPlant.cs` (pump, encoder/key bounce, display registers, buzzer/lamp, SPI/GPIO wiring, log, stamps), `mp_io.c`, `main.c`, a smoke firmware with switches, the measurements of section 9 and the first risk | every assumed constant has a number and a run id; `panel.evaluate` judges the model's log |
| 2 | plan writer from `panel.draw`, validator from `panel.evaluate`, `grade.py`, host suite | 1000 seeds in range; a truncated log is void |
| 3 | the reference in C for both levels, starters, C sketch line count | 40 seeds a level pass, margins at least 25 %, typed lines counted per level |
| 4 | image, statements, hints, `scenario.yaml`, `docs/`, budget, never-sleeping row | reference passes; starter passes its baseline only; no answer in the participant surface |
| 5 | mutants and alternatives as C patches, matrix, `margins.json`, gate, persona round | every row does what section 6 says at two seeds, or is corrected with its cause; the gate is the goal check |

## 9. Measured, assumed, unmeasured

**Measured elsewhere** (on other harnesses, not this one).

| Constant | Value | Run and place |
|---|---|---|
| harness tick; absolute sleeps and `k_timer` end up to 0.5 ms early, relative ones up to 0.5 ms late | 500 us | measured, bn02-p1 ([`../turnkeeper/SPEC.md`](../turnkeeper/SPEC.md):488); measured, tm02-main-6 ([`../tidemark/SPEC.md`](../tidemark/SPEC.md):465) and tick k at -0.3 + k*499.995 us ([`../tidemark/SPEC.md`](../tidemark/SPEC.md):476-477) |
| Renode quantum; interrupt latency | 100 us quantum; 101 us IRQ | measured, drv01-q3c ([`../tidemark/SPEC.md`](../tidemark/SPEC.md):80-81) |
| a model `LimitTimer` one-shot and periodic 10 ms expiry exact, byte-identical two-run logs | 8.2 ms busy end, 10 ms pushes | measured, drv01-q4 ([`../tidemark/SPEC.md`](../tidemark/SPEC.md):79-80) |
| Zephyr SPI does not call `FinishTransmission`; chip select is a board GPIO wired to the model | map form `gpioPortA: { 4 -> tm24_cs@0 }` | measured, drv01-q5e / drv01-q5d ([`../tidemark/SPEC.md`](../tidemark/SPEC.md):72-74) |
| interrupt rise to the work item's first frame, all bytes of a frame at the CS fall microsecond | 3 / 3 / 23 us; `FRAME_END dur_us=0` | measured, tm02-main-6 ([`../tidemark/SPEC.md`](../tidemark/SPEC.md):472-473, 499-500) |
| Hall/GPIO edge to the callback | 3 / 5 / 11 us (least, median, most) | measured, mt02-lat1 ([`../steadycut/SPEC.md`](../steadycut/SPEC.md):556) |
| sleeps round up to the tick plus one; 2 ms -> 5 ticks = 2500 us | 500 us tick | measured, tm02-main-6 ([`../tidemark/SPEC.md`](../tidemark/SPEC.md):465-466) |
| model register accesses are dear (wait in instructions, not reads) | 16000 reads a word | LEDGER, 28 Dec 05:14 ([`../../results/LEDGER.md`](../../results/LEDGER.md):3725) |

**Assumed, step 1 measures, before any limit is final**

| What | In the model | Measurement |
|---|---|---|
| model-driven GPIO input edges on PC0..PC3 to the firmware's `mp_input_read` and to an interrupt callback | exact at the driven time, within the 100 us quantum | one burst of 200 edges, driven time vs handler time, both polling and callback |
| display write over SPI from the firmware to the model's row/column registers, and the model's log stamp | 0 us; all writes seen in order | a full redraw of two rows and a burst of 50 writes; stamps and text |
| `mp_pump_read` snapshot cost and the number of register accesses a run | 0 us | stamps of pump reads, processor seconds |
| buzzer and lamp GPIO edges from the firmware to the model | 0 us, within a quantum | a 50-edge toggle at 100 ms, stamp difference |
| the bounce of the C# model (encoder single-line bounce, key closures with parity) and the reference's latency in Renode | sections 3 and "Margins" | 40 seeds a level: worst onset, turn, step, status, ack, silence, resound; 25 % margins |
| wall seconds, processor seconds and memory of a run; a never-sleeping loop under the budget | section 8 | 10 seeds a level, budget and never-sleeping row in step 4 |
| two runs of one plan, same seed | byte-equal | two equal reference rows compare `panel.log` |

**The first risk, as a question:** *does `PanelPlant.cs` driving STM32 GPIO inputs with drawn
5..20 ms single-line bounce, and receiving display writes over SPI, give the same verdicts as
`panel.py`?* In particular: does the full signed table without debounce (`raw_irq`, `raw_poll`)
pass `encoder` on every seed; does the rising-edge-of-A decoder `edge_a_rising` fail `encoder`
on every seed; does `key_edge_nodeb` fail `step` on every seed and `key_poll_nodeb` fail `step`
on about 70 % of seeds over both bases; does `no_hysteresis` fail `hysteresis` on every seed?
Measurement: step 1 flies the smoke firmware with switches `decode_reversed`, `decode_half`,
`edge_a_rising`, `poll_120ms`, `key_edge_nodeb`, `key_poll_nodeb`, `no_hysteresis`,
`threshold_at_clear`, `no_min_duration`, `no_latch`, `ack_ignored`, `silence_ignored`,
`buzzer_steady`, `priority_lowest` and the accepted `raw_irq`, `raw_poll` on 5 seeds each and
compares the failed check sets with `panel.py`'s. It serves if every always-row fails its named
check on every seed, `key_poll_nodeb` fails `step` on the same order of seeds (not on every),
`raw_irq`/`raw_poll` pass every seed, and no check appears that section 6 does not list.

**Second risk:** the plan's 10 ms reference loop and the model's 20 ms plant grid make the
reference's onset latency near 100.4 ms; if Renode's firmware loop phase or the model's input
latency moves it by more than a few ms, the 100 ms minimum duration and the 400 ms onset limit
still leave 75 % margin, but the `spike` check's 50..70 ms pulses need a poll to fall inside each
pulse more than once when the minimum duration is 20 ms; step 1 checks the first risk switch
before the 40-seed margin run.

**Not observable on the twin:** contrast, flicker and pixel timing of the display; buzzer pitch;
the operator's reaction time (drawn by the model); encoder detents; GPIO electrical bounce below
the model's edges; real pump pressure dynamics (values are drawn).

## Margins

Worst reference value over 1000 seeds a base, reference and then the accepted alternative
nearest the limit. Microseconds.

| L | Quantity | Limit | Reference | Margin | Class | Worst alternative | Its margin |
|---:|---|---:|---:|---:|---|---|---:|
| 1 | alarm shown from raw crossing | 400000 | 400 | 99.9 % | quantised (10 ms poll) | 400 `poll_5ms` | 99.9 % |
| 2 | alarm shown from raw crossing | 400000 | 100400 | 74.9 % | includes 100 ms duration | 100400 `silence_1800ms` | 74.9 % |
| 2 | buzzer on from raw crossing | 400000 | 100400 | 74.9 % | includes 100 ms duration | 100400 | 74.9 % |
| 1, 2 | turn shown from last gross edge | 500000 | 50400 | 89.9 % | quantised (10 ms poll) | 70400 `debounce_50ms` | 85.9 % |
| 1, 2 | step shown from push press | 500000 | 50400 | 89.9 % | quantised (10 ms poll) | 70400 `debounce_50ms` | 85.9 % |
| 1, 2 | flow shown from flow change | 500000 | 400 | 99.9 % | quantised | 400 | 99.9 % |
| 2 | alarm change after acknowledge | 500000 | 50400 | 89.9 % | quantised | 70400 `debounce_50ms` | 85.9 % |
| 2 | silence mutes from key press | 500000 | 50400 | 89.9 % | quantised | 70400 `debounce_50ms` | 85.9 % |
| 2 | buzzer returns, least | 1500000 | 2050400 | 36.7 % over | named 2.0 s, polled | 2050400 | 36.7 % over |
| 2 | buzzer returns, most | 2800000 | 2050400 | 26.8 % | quantised (10 ms poll) | 2070400 `debounce_50ms` | 26.1 % |
| 2 | minimum duration against the longest spike | 100000 | 70000 | 30.0 % over | named time | 70000 | 30.0 % over |
| 2 | key debounce window (reference) against the longest key bounce | 30000 | 20000 | 33.3 % over | named time | 20000 (5 ms window `debounce_5ms` also passes by the 10 ms poll) | 33.3 % over |

No accepted alternative is within one tick (500 us) of a limit. The nearest reference margin is
26.8 % (`resound`, 2.8 s); the nearest accepted alternative is 26.1 %. The nearest natural
design outside is a 500 ms poll loop at 1020 ms against 500 ms (104 % over); a 200 ms poll loop
is inside by 16 % on display and 20 % over on onset.

## Decisions bent

1. **D4, bounce and debounce (replaces mp01's opposite-corner bounce).** Encoder bounce is
   physical: on a gross transition only the changing line toggles (1 to 3 returns, 2 to 6 extra
   edges) inside its drawn 5..20 ms window and settles at the new value; the other line is
   steady and lines never change in the same instant. A full signed transition table without
   debounce is therefore correct on every seed and is an accepted alternative (`raw_poll`,
   `raw_irq`); `debounce_5ms` (5 ms window on the 10 ms poll) also passes every seed and is
   accepted. Debounce is taught on the knob's push switch, whose double registration changes
   the rate step: every plan has one press with an even and one with an odd number of extra
   closures (release bounce has a drawn even number of extra closures), and a turn after each
   press. An edge-interrupt firmware without key debounce (`key_edge_nodeb`) fails `step` and
   `encoder` on every seed by the odd press (an even number of rising edges leaves the step
   unchanged); a 10 ms poll without key debounce (`key_poll_nodeb`) is `sometimes` (section 6):
   it fails on about 70 % of seeds over both bases because the poll samples some bounce
   closures and release re-closures, and passes when the sampled rising edges happen to leave
   the parity right. `no_debounce` as an encoder mutant is gone (full-table decode without
   debounce is accepted); the encoder mutants are decoders students write that bounce breaks
   or that count wrongly (`decode_reversed`, `decode_half`, `decode_detent_only`,
   `edge_a_rising`, `poll_120ms`, `rate_step_4`, `ignores_turn_in_alarm`, `rate_zero`).
2. **D5, level 1 sound.** Level 1 has no buzzer or lamp; its alarm line is the raw truth table
   without memory ("show the state"), and the alarm/buzzer/latch checks are level 2's. The plan
   holds every guarantee at both levels so level 1's draw is the same shape.
3. **D5, buzzer pattern.** The pattern is part of level 2 (half-periods 100/250/500 ms), judged
   from `BZ` edges in constant-priority, unsilenced stretches; a steady buzzer or one period
   for all priorities fails.
4. **D3, acknowledge while active and the silence window.** The rule is stated: acknowledge
   clears the latch of every condition; a condition still active remains annunciated and leaves
   when it clears. The silence named time is 2.0 s, judged as still muted at 1.5 s and sounding
   again by 2.8 s, so a 1.8 s alternative (`silence_1800ms`) is accepted without landing on a
   limit.
5. **D9, `sometimes` row.** 17 level 1 and 35 level 2 mutants; `key_poll_nodeb` is the one
   `sometimes` row (share 0.719/0.698 at level 1 and 0.700/0.675 at level 2 over the two bases;
   not in the "caught on every seed" count). Every other mutant fails its named check on every
   seed of both bases; `loop_800ms`'s collateral checks are 1.000 on both bases. The host suite
   kills the pure-function mutants; the encoder, key, alarm and timer mutants are caught by the
   run checks.
6. **D2, harness API.** `mp_on_input` is optional and the statement allows polling or interrupt
   edges; the reference polls every 10 ms. The pure debouncer is a 30 ms stable window (30 Dec:
   the host suite judges it exactly, and a red suite ends the run, so it cannot also admit the
   edge-lockout, 5 ms and 50 ms methods; those stay accepted on the twin, in `medpanel.c`).
7. **D10, measured constants.** Only the tick (500 us), the quantum (100 us), the interrupt
   latency (101 us) and the GPIO-edge-to-callback latency (3..11 us) are measured elsewhere; the
   GPIO drive, SPI display write and pump-read costs are assumed and listed for step 1. All
   threshold and time choices are the lab's statement, not measurements.
8. **D1, log lines.** The model logs `S` on every pump change and t=0 rather than every 10 ms tick;
   the validator reconstructs the piecewise-constant truth from changes. The log still carries
   every input edge, every display write, every output edge, `STAMP` every 100 ms and `END`.
   D6, D7 and D8 are not bent: the display is judged on content at instants, both full and
   change-only writes pass, the twin's limits are named in section 1, and nine/ten
   alternatives differ in behaviour and pass every check.