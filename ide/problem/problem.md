# MedPanel, level 1: read the knob, show the state

An infusion pump (one STM32F4 Discovery) has a two-line text display and a rotary encoder with a push switch. A trusted pump plant gives your firmware measured flow, reservoir, line pressure, air and battery. You write the panel at level 1, "read the knob, show the state": decode the encoder, debounce the keys, show the set rate and measured flow, and show the raw alarm condition of highest priority. The alarm row has no memory, no sound and no lamp. This statement is the standard: the rules and numbers are the lab's own and claim conformance to no medical-device standard; what it does not say is not graded.

## What you get

|File|Whose|
|---|---|
|`firmware/src/mp_pure.c`|**yours**: `mp_debounce_init`, `mp_debounce_step`, `mp_decode_step`, `mp_alarm_true`, `mp_priority`|
|`firmware/src/medpanel.c`|**yours**: `mp_app` and the rest of the panel|
|`firmware/include/medpanel.h`, `firmware/include/mp_pure.h`|given: constants, structs, prototypes|
|`firmware/src/main.c`, `firmware/src/mp_io.c`|given: start-up, I/O, clock, registers|
|`firmware/prj.conf`, `firmware/boards/stm32f4_disco.overlay`, `firmware/CMakeLists.txt`|given: build|
|`firmware/tests/test_pure.c`, `firmware/tests/run.sh`|given: host suite|
|`renode/README.md`|given: hardware and log|

The grader replaces given files with its own copies; edits there have no effect. You write only the two `src` files.

Functions in `medpanel.h`:

|Function|Who calls it|Unit and effect|Waits?|
|---|---|---|---|
|`mp_now_us()`|you|simulated time in microseconds|no|
|`mp_sleep_us(us)`|you|sleeps `us` microseconds on the 500 us tick|yes|
|`mp_pump_read(p)`|you|plant snapshot: flow mL/h, reservoir mL, pressure mmHg, air uL, battery %|no|
|`mp_input_read()`|you|PC0..PC4 bits: 0 A, 1 B, 2 silence, 3 ack, 4 push (1 high or pressed)|no|
|`mp_on_input(cb)`|you, optional|registers `cb` on every edge of those lines, interrupt context|no|
|`mp_display_write(row, col, text, n)`|you|writes `n` characters at `col` of `row`, `col+n <= 24`|no|
|`mp_buzzer(on)`|you|buzzer output PB5 (unused)|no|
|`mp_lamp(on)`|you|lamp output PB6 (unused)|no|
|`mp_app()`|harness `main`|your main loop after set-up|you decide|


## Terms

|Term|Meaning|
|---|---|
|quarter step|one change of one encoder line: 16 per full turn of four detents.|
|detent|one click stop; four are 16 quarter steps.|
|quadrature (A and B)|lines PC0 (A, bit 0) and PC1 (B, bit 1), state `A + 2*B`.|
|contact bounce|the 5 to 20 ms of rapid contact toggling on each press or release; encoder bounce moves one line, a key adds 1 to 4 closures.|
|debounce|accepting a key's new value only after 30 ms unchanged (the stable window).|
|trip threshold|the field value at which a raw condition is true: at or above for high, at or below for low.|
|raw condition|true when the field is at or past trip now, with no memory or duration.|
|priority (H, M, L)|fixed importance: occlusion and air are H, reservoir M, battery L; H is highest.|
|set rate|rate in mL/h shown as `RATE=`, from 60 mL/h, clamped 10 mL/h to 250 mL/h.|
|step|mL/h per quarter step, shown as `S=`: 1 or 10, starting at 1, toggled by push.|
|push switch|encoder push contact PC4 (bit 4), which toggles the step.|
|measured flow|plant's current flow in mL/h, shown as `FLOW=`.|
|window|a stretch of the run in which the same conditions hold: one, none (a clear window), or two and more (an overlap).|
|clear|a raw condition becoming false.|
|operator event|a key press or turn (`EV`).|
|host|your computer, where the host suite runs.|
|pure functions|the five functions of `mp_pure.h`, tested on the host.|
|edge|one input line change, logged as `IN`.|
|grader|the program that builds, runs and judges.|
|plan|the values and events drawn for one run.|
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

A high condition trips at or above its trip threshold; a low condition trips at or below it. Level 1 has no clear threshold and no memory: a condition holds exactly when its raw condition is true.

|Condition|Field|Unit|Direction|Trip|Priority|
|---|---|---|---|---:|---|
|OCCLUSION|pressure|mmHg|high|450|H|
|AIR|air|uL|high|70|H|
|RESERVOIR|reservoir|mL|low|30|M|
|BATTERY|battery|%|low|15|L|

Indexes: 0 occlusion, 1 air, 2 reservoir, 3 battery. When several raw conditions hold, row 1 shows the highest priority (H over M over L); priority ties go to the earlier condition in the fixed order OCCLUSION, AIR, RESERVOIR, BATTERY, so OCCLUSION is shown before AIR. With none holding, row 1 shows `ALARM NONE`.

<!-- example E4 -->
E4: occlusion and reservoir both hold:

|active conditions|`mp_priority`|row 1 (24 columns)|
|---|---|---|
|0, 2|0|`ALARM H OCCLUSION       `|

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

- **R1** Row 0's set rate moves by the decoded quarter steps times the current step: +step clockwise, -step counter-clockwise, bounce not counted, also during an alarm. Limit: 500 ms. Check `encoder`: from the turn's last quarter step's first line change (its bounce follows) to row 0 rate in mL/h (clamped 10 mL/h to 250 mL/h) 500 ms later.
- **R2** Row 0 shows the set rate and the measured flow the plant last gave. Limit: 500 ms. Check `status`: from each flow change in a plant `S` line to row 0's `FLOW=` in mL/h 500 ms later.
- **R3** Row 1 shows each raw condition while it holds, the highest priority when several hold, and `ALARM NONE` when none holds; it clears when none holds. Limit: 400 ms. Checks `alarm` (single conditions, clear windows) and `priority` (overlap windows): from a raw trip, clear or overlap start to row 1 400 ms later; a state that lasts less than 400 ms is not judged.
- **R4** Quadrature decode, debounce, alarm truth table and priority selector pass the host suite. Limit: exact (each call compared with its returned value). Check `host-tests`, host suite, on each pure function call.
- **R15** The push switch toggles the step between 1 mL/h and 10 mL/h per quarter step, shown as `S= 1` or `S=10`; bounce must not toggle it twice; a turn then moves the rate by the current step per quarter step. Limit: 500 ms. Check `step`: from the push press (`EV key push`) to row 0's `S=` 500 ms later, and from a turn's last quarter step's first line change (its bounce follows) to its row 0 500 ms later; `encoder` judges the rate after the turn.

**Free design choices.** Not prescribed: encoder decode (full signed table without debounce, on edge callback or poll, or with debounce); key debounce (30 ms, 50 ms, edge-lockout, or 5 ms on a 10 ms poll), but `mp_debounce_step` has one contract, the 30 ms window, and any other debounce method lives in `medpanel.c`; polling every 5, 10 or 20 ms or edge timestamping; absolute or relative timers; whole-row, both-row or changed-column display writes.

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
|`alarm`|3|R3: raw condition on row 1|
|`priority`|2|R3: highest priority shown|

A red `build` or `host-tests` ends the run: no simulation runs and the rest are "not run"; a red `trusted-inputs` also ends it. Every check must pass; the points sum to 17. Read the first failing check in this order: `build`, `host-tests`, `trusted-inputs`, `run-completes`, `encoder`, `step`, `status`, `alarm`, `priority`.

## How to run

`bash firmware/tests/run.sh` compiles `src/mp_pure.c` and runs the host cases, printing `ok <name>` or `FAIL <name>: expected, got` and a count line; exit 0 only if all pass. The grader restores the given files, builds, runs the host suite, checks `trusted-inputs`, flies against `PanelPlant` in Renode, judges `panel.log` and writes `/workspace/output/report.html`, `panel.log` and `results.json`. A run simulates 20.7 s; values and events are drawn each run. The console is not graded.

`panel.log` lines start with virtual microseconds and a tag:

```
0 S 94 402 256 13 94
4160000 EV key silence 300000
1200000 EV turn 1 4
4160000 IN 2 1
10505 D 0 0 24 RATE= 60 FLOW= 94 S= 1  
100000 STAMP
20700000 END
```

`S flow reservoir pressure air battery` is the pump state; `EV key <name> <hold_us>` a key press and hold in us; `EV turn <dir> <counts>` a turn (+1 clockwise, -1 counter-clockwise, quarter steps); `IN <bit> <value>` an input edge; `D <row> <col> <n> <text>` a display write; `BZ` and `LAMP` lines are output edges and come only with level 2; `STAMP` every 100 ms; `END` at plan end. The firmware cannot write `panel.log`.

Wait with `mp_sleep_us`; a loop that waits by reading the clock or the inputs, without sleeping, is stopped before half of the plan and fails `run-completes`. A run is stopped after 50 s of processor time. A run stopped at this limit fails when your firmware used it up: less than a quarter of the run was reached (a loop that reads a register or the clock again and again slows the emulation that much, also when it is short), your processor was found busy for more than 60 % of the time, or the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably busy, so run it again. A reset of the chip starts your firmware again from flash and keeps the RAM; the plant, the display content and the log carry on, and the run is not restarted. A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address.

## What the twin cannot see

Contrast, flicker and pixel timing of the display are not graded; a write is judged on the text the model holds. The buzzer's pitch is not graded; its on/off edges are. The operator's reaction time is drawn by the model and is not yours. Encoder detents are a mechanical detail: the statement counts quarter steps, and the model drives them.

## Where to start

1. Write the five pure functions in `src/mp_pure.c`; `bash firmware/tests/run.sh` turns `host-tests` green.
2. In `mp_app`, read the plant and inputs, write both rows, sleep with `mp_sleep_us`; `run-completes` turns green.
3. Drive row 1 from `mp_alarm_true` and `mp_priority`; `alarm` and `priority` turn green.
4. Show `RATE=`, `FLOW=` and `S= 1` on row 0; `status` turns green.
5. Debounce the push switch and toggle the step; `step` turns green.
6. Decode the encoder with `mp_decode_step`, apply the current step and clamp; `encoder` turns green and `run-completes` stays green.
