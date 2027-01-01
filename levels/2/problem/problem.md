# MedPanel, level 2: alarms that behave

An infusion pump (one STM32F4 Discovery) has a two-line text display, a rotary encoder with a push switch, and two keys, silence and acknowledge. A trusted pump plant gives your firmware measured flow, reservoir, line pressure, air and battery. You write the panel at level 2, "alarms that behave": level 1's encoder, keys, status line and raw alarm table, plus thresholds with hysteresis, a 100 ms minimum duration, a latch, acknowledge, silence and re-sound, a per-priority buzzer, an alarm lamp, and the rule for a turn during an alarm. This statement is the standard: the rules and numbers are the lab's own and claim conformance to no medical-device standard; what it does not say is not graded. The level 2 starter is a working level 1 solution with `TODO(level 2)` marks.

## What you get

|File|Whose|
|---|---|
|`firmware/src/mp_pure.c`|given at this level; you may change it: `mp_debounce_init`, `mp_debounce_step`, `mp_decode_step`, `mp_alarm_true`, `mp_priority`|
|`firmware/src/medpanel.c`|**yours**: `mp_app`, level 1 code plus `TODO(level 2)` marks|
|`firmware/include/medpanel.h`, `firmware/include/mp_pure.h`|given: constants, structs, prototypes|
|`firmware/src/main.c`, `firmware/src/mp_io.c`|given: start-up, I/O, clock, registers|
|`firmware/prj.conf`, `firmware/boards/stm32f4_disco.overlay`, `firmware/CMakeLists.txt`|given: build|
|`firmware/tests/test_pure.c`, `firmware/tests/run.sh`|given: host suite|
|`renode/README.md`|given: hardware and log|

The grader replaces given files with its own copies; edits there have no effect. You write only the two `src` files.

The level 2 starter is a working level 1 solution with `TODO(level 2)` marks where the new work goes. Untouched, it scores 14 of 36. In 20 measured runs it passed 0 of 20 on exactly `onset`, `hysteresis`, `spike`, `latch`, `ack`, `silence`, `resound`, `buzzer` and `lamp`. It passes the others every time: `build`, `host-tests`, `trusted-inputs`, `run-completes`, `encoder`, `step`, `status` and `priority`.

Functions in `medpanel.h`:

|Function|Who calls it|Unit and effect|Waits?|
|---|---|---|---|
|`mp_now_us()`|you|simulated time in microseconds|no|
|`mp_sleep_us(us)`|you|sleeps `us` microseconds on the 500 us tick|yes|
|`mp_pump_read(p)`|you|plant snapshot: flow mL/h, reservoir mL, pressure mmHg, air uL, battery %|no|
|`mp_input_read()`|you|PC0..PC4 bits: 0 A, 1 B, 2 silence, 3 ack, 4 push (1 high or pressed)|no|
|`mp_on_input(cb)`|you, optional|registers `cb` on every edge of those lines, interrupt context|no|
|`mp_display_write(row, col, text, n)`|you|writes `n` characters at `col` of `row`, `col+n <= 24`|no|
|`mp_buzzer(on)`|you|buzzer output PB5, on when 1|no|
|`mp_lamp(on)`|you|lamp output PB6, on when 1|no|
|`mp_app()`|harness `main`|your main loop after set-up|you decide|


## Terms

|Term|Meaning|
|---|---|
|quarter step|one change of one encoder line: 16 per full turn of four detents.|
|detent|one click stop; four are 16 quarter steps.|
|quadrature (A and B)|lines PC0 (A, bit 0) and PC1 (B, bit 1), state `A + 2*B`.|
|contact bounce|the 5 to 20 ms of rapid toggling on a contact edge; encoder bounce moves one line, a key adds 1 to 4 closures.|
|debounce|accepting a key's new value only after 30 ms unchanged (the stable window).|
|trip threshold|the field value at which a raw condition becomes true: at or above for high, at or below for low.|
|clear threshold|the field value at which a condition is safe again: at or below for high, at or above for low.|
|raw condition|true when the field is at or past trip now, before qualification.|
|band|the values between clear and trip where the previous state holds.|
|hysteresis|two thresholds instead of one: a value in the band between them keeps the state it had.|
|minimum duration|the 100 ms raw must hold past a threshold continuously before active turns on or off; shorter spikes raise nothing.|
|active|a condition's qualified state: on after raw held past trip for 100 ms, off after raw held past clear for 100 ms.|
|latch|a bit set at active onset, cleared for all conditions at once by acknowledge, not cleared when the condition clears; set means latched.|
|annunciated|active or latched; an annunciated condition is an alarm, and drives row 1, buzzer and lamp.|
|acknowledge|the ack key press on PC3 (bit 3), which clears every latch; a latch it cleared is acknowledged.|
|silence|the silence key press on PC2 (bit 2) that mutes the buzzer for 2.0 s while something is annunciated.|
|re-sound|the buzzer turning on again when a silence expires while something is annunciated.|
|half-period|the time the buzzer stays on or off between edges: 100 ms for H, 250 ms for M, 500 ms for L.|
|priority (H, M, L)|fixed importance: occlusion and air are H, reservoir M, battery L; H is highest.|
|set rate|rate in mL/h shown as `RATE=`, from 60 mL/h, clamped 10 mL/h to 250 mL/h.|
|step|mL/h per quarter step, shown as `S=`: 1 or 10, starting at 1, toggled by push.|
|push switch|encoder push contact PC4 (bit 4), which toggles the step.|
|measured flow|plant's current flow in mL/h, shown as `FLOW=`.|
|window|a stretch of the run in which the same conditions hold: one, none (a clear window), or two and more (an overlap).|
|clear|the field reaching the clear threshold; the condition leaves active 100 ms later.|
|crossing|a field passing trip.|
|onset|a condition becoming active.|
|spike|a raw excursion shorter than 100 ms.|
|hover|a drawn stretch inside the band: hover-off while off, hover-on after acknowledge.|
|episode|one trip, clear and acknowledge.|
|buzzer|tone on PB5 (`mp_buzzer`), judged from `BZ`.|
|lamp|indicator on PB6 (`mp_lamp`), judged from `LAMP`.|
|edge|one input or output change, logged as `IN`, `BZ` or `LAMP`.|
|sounding|not muted; on or toggling.|
|stretch|a one-priority buzzer interval.|
|pattern|on and off edges at the half-period.|
|silenced|muted during a silence.|
|expiry|the end of a silence.|
|operator event|a key press or turn (`EV`).|
|host|your computer and the host suite.|
|pure functions|the five functions of `mp_pure.h`.|
|grader|the program that builds, runs and judges.|
|plan|the values and events drawn for a run.|
|twin, model|the trusted plant model.|
|void|a run the platform could not judge.|

## The display

Row 0, 24 columns: `RATE= 60 FLOW= 94 S= 1  `

|Columns|Field|
|---:|---|
|0 to 4|`RATE=`|
|5 to 7|set rate, 3 digits right aligned|
|8|space|
|9 to 13|`FLOW=`|
|14 to 16|measured flow, 3 digits right aligned|
|17|space|
|18 to 19|`S=`|
|20 to 21|step, 2 digits right aligned (` 1` or `10`)|
|22 to 23|spaces|

Row 1, 24 columns: `ALARM H OCCLUSION       `

|Columns|Field|
|---:|---|
|0 to 4|`ALARM`|
|5|space|
|6|`H`, `M` or `L`; with no alarm `ALARM NONE` in columns 0 to 9|
|7|space|
|8 to 23|`OCCLUSION`, `AIR`, `RESERVOIR` or `BATTERY`, padded with spaces|

Both rows start as 24 spaces. A write of `n` characters at `col` replaces only columns `col..col+n-1`; a shorter write leaves the rest as it was, so clear or rewrite the whole row when text shrinks. The display takes characters and no end byte: a string's end byte that you send is shown as `?` and the row is wrong. `snprintf` writes one, so give it a buffer of 25 bytes for a full row and send 24. `mp_display_write` drops what would lie behind column 23.

<!-- example E3 -->
E3: row 0 for two values:

|rate|flow|step|row 0 (24 columns)|
|---:|---:|---:|---|
|60|85|1|`RATE= 60 FLOW= 85 S= 1  `|
|130|0|10|`RATE=130 FLOW=  0 S=10  `|

## The conditions

A high condition trips at or above its trip threshold and clears at or below its clear threshold; a low condition trips at or below trip and clears at or above clear. Thresholds are inclusive: a value exactly at trip is raw, and a value exactly at clear is safe.

|Condition|Field|Unit|Direction|Trip|Clear|Priority|
|---|---|---|---|---:|---:|---|
|OCCLUSION|pressure|mmHg|high|450|400|H|
|AIR|air|uL|high|70|40|H|
|RESERVOIR|reservoir|mL|low|30|45|M|
|BATTERY|battery|%|low|15|25|L|

Indexes: 0 occlusion, 1 air, 2 reservoir, 3 battery. A raw condition must hold for 100 ms before active turns on and past clear for 100 ms before active turns off; a shorter spike raises nothing. When several conditions are annunciated, row 1 shows the highest priority (H over M over L); priority ties go to the earlier condition in the fixed order OCCLUSION, AIR, RESERVOIR, BATTERY, so OCCLUSION is shown before AIR. With none annunciated, row 1 shows `ALARM NONE`.

<!-- example E4 -->
E4: occlusion and reservoir both annunciated:

|active conditions|`mp_priority`|row 1 (24 columns)|
|---|---|---|
|0, 2|0|`ALARM H OCCLUSION       `|

Two hover examples from the draw, each with a value inside the band:

|Case|Condition and value|What the panel shows|
|---|---|---|
|hover-off|occlusion off, pressure 412 mmHg (inside the band 400 to 450 mmHg)|`ALARM NONE`, buzzer silent, lamp off|
|hover-on|occlusion annunciated, pressure 415 mmHg (inside the band 400 to 450 mmHg)|`ALARM H OCCLUSION`, buzzer sounding, lamp on|

## The pure functions

Your pure functions are in `src/mp_pure.c`, run on the host.

|Function|What it returns|
|---|---|
|`mp_debounce_init(d)`|resets `d` to raw 0, stable 0, `since_us` 0; a debouncer starts at 0.|
|`mp_debounce_step(d, raw, now_us, out)`|true when `raw` held a new value for 30 ms continuously and writes it to `*out`; false otherwise, and then `*out` does not matter. The 30 ms count runs from the call that first saw the new value; at exactly 30000 us it is accepted; a pulse shorter than 30 ms returns false.|
|`mp_decode_step(prev_ab, cur_ab)`|A is bit 0, B is bit 1: +1 clockwise quarter step (states 0, 2, 3, 1, 0), -1 counter-clockwise, 0 when unchanged and 0 when both lines changed at once.|
|`mp_alarm_true(cond, p)`|`cond` is 0 occlusion, 1 air, 2 reservoir or 3 battery; true when that field is at or beyond its trip value in the alarm direction, false otherwise. At the trip value itself it is true: pressure 450 true, 449 false; reservoir 30 true, 31 false; air 70 true; battery 15 true.|
|`mp_priority(active)`|index 0 to 3 of the shown condition, occlusion before air when both are active, or -1 when nothing is active.|

<!-- example E1 -->
E1: one clockwise detent:

|prev|cur|`mp_decode_step`|
|---:|---:|---:|
|0|2|+1|
|2|3|+1|
|3|1|+1|
|1|0|+1|

<!-- example E2 -->
E2: a bouncing key, raw 1 at 100000 us, 0 at 103000 us, then 1 from 106000 us:

|time_us|raw|returned|last accepted value|
|---:|---:|---:|---:|
|100000|1|0|0|
|103000|0|0|0|
|106000|1|0|0|
|135999|1|0|0|
|136000|1|1|1|
|166000|1|0|1|

The call at 136000 us is the first that returns true.

## The rules

Limits are deadlines in simulated time, between logged events. A loop of 10 to 20 ms is well inside; nothing asks for one. Each rule names its limit, the check that judges it, and from which event to which the time is counted in `panel.log`.

- **R1** Row 0's set rate moves by the decoded quarter steps times the current step: +step clockwise, -step counter-clockwise, bounce not counted, also during an alarm; a turn during an alarm neither acknowledges nor silences. Limit: 500 ms. Check `encoder`: from the turn's last quarter step's first line change (its bounce follows) to row 0 rate in mL/h (clamped 10 mL/h to 250 mL/h) 500 ms later.
- **R2** Row 0 shows the set rate and the measured flow the plant last gave. Limit: 500 ms. Check `status`: from each flow change in a plant `S` line to row 0's `FLOW=` in mL/h 500 ms later.
- **R3** Row 1 shows the highest-priority annunciated condition and `ALARM NONE` when none is annunciated. Limit: 400 ms from a plant change, 500 ms after an acknowledge. Check `priority`: from the start of a window with two priorities annunciated or an acknowledge to row 1 at the limit.
- **R4** Quadrature decode, debounce, alarm truth table and priority selector pass the host suite. Limit: exact (each call compared with its returned value). Check `host-tests`, host suite, on each pure function call.
- **R5** Each condition's active onset is shown on row 1 and sounded (buzzer ON). Limit: 400 ms from the raw crossing, including the 100 ms minimum duration. Check `onset`: from the raw crossing to row 1 and a `BZ` ON edge within 400 ms.
- **R6** When several conditions are annunciated row 1 shows the highest priority; after an acknowledge removes the highest, the next is shown. Limit: 400 ms (plant change), 500 ms (ack). Check `priority`: from the start of an overlap or an acknowledge to row 1 at the limit.
- **R7** Hysteresis and minimum duration: with the trip and clear thresholds in the table of conditions, a value hovering inside the band does not chatter off or on; a spike shorter than 100 ms raises nothing. Limit: exact. Checks `hysteresis`: row 1 across hover windows (`ALARM NONE` at 500 ms into and after hover-off, condition shown throughout hover-on), and `spike`: row 1 `ALARM NONE` from spike start to 1 s after end.
- **R8** Latch: a condition that clears (at or past its clear threshold in the table of conditions) before acknowledge stays annunciated (display, lamp, buzzer) until acknowledged and leaves within the ack limit. Limit: 500 ms. Check `latch`: from occlusion clear to row 1 and buzzer at clear+500 ms, and from acknowledge to row 1 at ack+500 ms.
- **R9** Acknowledge clears all latches at once; a cleared condition leaves annunciated within the limit, an active condition stays annunciated and leaves when it clears. Limit: 500 ms. Check `ack`: from each acknowledge to row 1 and buzzer at press+500 ms and again after the condition clears.
- **R10** Silence pressed while something is annunciated mutes the buzzer within 500 ms of the press, keeps it muted at 1.5 s and shows the alarm and lamp throughout; pressed again it restarts the 2.0 s; an acknowledge during the 2.0 s clears the latches but does not end the silence; with nothing annunciated a silence press does nothing. Limit: 500 ms / at 1.5 s. Check `silence`: from press to `BZ` off, no `BZ` ON from press+500 ms to press+1.5 s, and row 1 and `LAMP` at press+1.4 s. A press that finds nothing annunciated comes shortly before the first alarm: `onset` asks that this alarm sounds.
- **R11** Re-sound: after a silence of 2.0 s the buzzer sounds again by 2.8 s if something is still annunciated. Limit: buzzer ON in [press+1.5 s, press+2.8 s]. Check `resound`: from press to the first `BZ` ON edge in that window.
- **R12** Buzzer pattern: toggles at the half-period of the priority row 1 shows (H 100 ms, M 250 ms, L 500 ms), each edge within 25 %, starting ON at annunciated onset and off while nothing is annunciated or silenced; it actually toggles. Limit: edge spacing 75 % to 125 % of half-period. Check `buzzer`: between `BZ` edges in a stretch of one priority without silence; the first and last 400 ms of a stretch are not judged.
- **R13** Lamp on whenever anything is annunciated (active, latched or silenced) and off within the limit when none is. Limit: 500 ms. Check `lamp`: from each annunciation onset and clear to `LAMP` at +500 ms.
- **R14** Run completes: the model writes `STAMP` every 100 ms from its own clock and `END` at plan end; Renode exits 0 with its finishing marker. Limit: exact ending. Check `run-completes`: from plan start to `END` and the marker.
- **R15** The push switch toggles the step between 1 mL/h and 10 mL/h per quarter step, shown as `S= 1` or `S=10`; bounce must not toggle it twice; a turn then moves the rate by the current step per quarter step. Limit: 500 ms. Check `step`: from the push press (`EV key push`) to row 0's `S=` 500 ms later, and from a turn's last quarter step's first line change (its bounce follows) to its row 0 500 ms later; `encoder` judges the rate after the turn.

<!-- example E5 -->
E5: one latch episode: occlusion trips, becomes active and annunciated, clears before acknowledge, and the acknowledge clears the latch:

```
4720000 S 0 402 480 13 94
4820957 BZ 1
4820957 LAMP 1
4821000 D 1 0 24 ALARM H OCCLUSION       
5720000 S 130 402 256 13 94
6620000 EV key ack 400000
6650939 BZ 0
6650939 LAMP 0
6650939 D 1 0 24 ALARM NONE              
```

<!-- example E6 -->
E6: one silence in block B: the last `BZ` edge before the press, the press, the mute edge after it, and the first edge of the re-sound:

```
8420921 BZ 1
8440000 EV key silence 400000
8470920 BZ 0
10470900 BZ 1
```

**Free design choices.** Not prescribed: encoder decode (full signed table without debounce, on edge callback or poll, or with debounce); key debounce (30 ms, 50 ms, edge-lockout, or 5 ms on a 10 ms poll), but `mp_debounce_step` has one contract, the 30 ms window, and any other debounce method lives in `medpanel.c`; polling every 5, 10 or 20 ms or edge timestamping; absolute or relative timers; silence 1.8 to 2.3 s; whether an alarm that begins while a silence is running sounds at once or when the silence ends (no run has one, so no check asks); whether the pattern starts again or goes on when the priority changes; whole-row, both-row or changed-column display writes; a state machine per condition or per alarm.

## The checks

|Check|Points|What it asks|
|---|---:|---|
|`build`|1|the firmware builds|
|`host-tests`|1|pure functions right on the host|
|`trusted-inputs`|1|grader files unchanged|
|`run-completes`|1|run reaches plan end|
|`encoder`|3|R1: rate follows quarter steps|
|`step`|3|R15: push toggles step|
|`status`|2|R2: row 0 set rate and flow|
|`priority`|2|R3, R6: highest priority shown|
|`onset`|3|R5: each condition's onset shown and sounded|
|`hysteresis`|3|R7: hysteresis keeps the alarm line steady in the band|
|`spike`|2|R7: a spike shorter than 100 ms raises nothing|
|`latch`|3|R8: a cleared condition stays annunciated until acknowledged|
|`ack`|3|R9: acknowledge clears latches and keeps active conditions|
|`silence`|3|R10: silence mutes the buzzer but not the display or lamp|
|`resound`|2|R11: the buzzer sounds again when silence expires|
|`buzzer`|2|R12: the buzzer follows the priority's pattern|
|`lamp`|1|R13: the lamp is on while anything is annunciated|

A red `build` or `host-tests` ends the run: no simulation runs and the rest are "not run"; a red `trusted-inputs` also ends it. Every check must pass; the points sum to 36. Read the first failing check in this order: `build`, `host-tests`, `trusted-inputs`, `run-completes`, `encoder`, `step`, `status`, `spike`, `hysteresis`, `onset`, `priority`, `latch`, `ack`, `silence`, `resound`, `buzzer`, `lamp`.

## How to run

`bash firmware/tests/run.sh` compiles `src/mp_pure.c` and runs the host cases, printing `ok <name>` or `FAIL <name>: expected, got` and a count line; exit 0 only if all pass. The grader restores the given files, builds, runs the host suite, checks `trusted-inputs`, flies against `PanelPlant` in Renode, judges `panel.log` and writes `/workspace/output/report.html`, `panel.log` and `results.json`. A run simulates 20.7 s; values and events are drawn again each run. The console is not graded.

`panel.log` lines start with virtual microseconds and a tag:

```
0 S 94 402 256 13 94
4160000 EV key silence 300000
1200000 EV turn 1 4
4160000 IN 2 1
10505 D 0 0 24 RATE= 60 FLOW= 94 S= 1  
4820957 BZ 1
4820957 LAMP 1
100000 STAMP
20700000 END
```

`S flow reservoir pressure air battery` is the pump state; `EV key <name> <hold_us>` a key press and hold in us; `EV turn <dir> <counts>` a turn (+1 clockwise, -1 counter-clockwise, quarter steps); `IN <bit> <value>` an input edge; `D <row> <col> <n> <text>` a display write; `BZ 0|1`, `LAMP 0|1` output edges; `STAMP` every 100 ms; `END` at plan end. The firmware cannot write `panel.log`.

Wait with `mp_sleep_us`; a loop that waits by reading the clock or the inputs, without sleeping, is stopped before half of the plan and fails `run-completes`. A run is stopped after 50 s of processor time. A run stopped at this limit fails when your firmware used it up: less than a quarter of the run was reached (a loop that reads a register or the clock again and again slows the emulation that much, also when it is short), your processor was found busy for more than 60 % of the time, or the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably busy, so run it again. A reset of the chip starts your firmware again from flash and keeps the RAM; the plant, the display content and the log carry on, and the run is not restarted. A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address.

## What the twin cannot see

Contrast, flicker and pixel timing of the display are not graded; a write is judged on the text the model holds. The buzzer's pitch is not graded; its on/off edges are. The operator's reaction time is drawn by the model and is not yours. Encoder detents are a mechanical detail: the statement counts quarter steps, and the model drives them.

## Where to start

1. `bash firmware/tests/run.sh` passes the 21 host cases already; keep `host-tests` green.
2. Replace the raw truth table with per-condition qualification (hysteresis and the 100 ms minimum duration, both edges), row 1 from active; `spike` and `hysteresis` turn green.
3. Drive the buzzer at the priority's half-period from annunciated onset (off when none or silenced), and the lamp whenever anything is annunciated; `onset`, `buzzer`, `lamp`, `ack` and `resound` turn green (the last two only until you add latches and silence: keep them so).
4. Set each latch at active onset, clear all latches on acknowledge; row 1, buzzer and lamp follow annunciated = active or latched; `latch` turns green.
5. On a silence press while anything is annunciated, mute the buzzer for 2.0 s (a new press restarts it), keep row 1 and the lamp; the buzzer sounds again on expiry; `silence` turns green.
6. Keep sleeping with `mp_sleep_us` and serving turns during an alarm; `encoder`, `step`, `status` and `run-completes` stay green.
