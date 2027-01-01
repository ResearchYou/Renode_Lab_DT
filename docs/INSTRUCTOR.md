# MedPanel for the instructor

Who writes the evidence of each check, and what the participant can control.
How the scenario is built is in [SCENARIO.md](SCENARIO.md), hints in [hints.md](hints.md).

## Evidence: who writes it

| Check | Evidence | Who writes it | Can the participant write it? | What that means |
|---|---|---|---|---|
| `build` | the compiler exit code and the ELF fetched from the sandbox (`trusted/tools/grade.py`) | the build compiler, in the sandbox | No. No ELF, no pass | A build error ends the run before the host suite and the simulation |
| `host-tests` | raw values of the compiled pure functions from the host suite (`labkit.hostjudge`, `firmware/tests/test_pure.c`) | the host suite runner | Yes, its own answers; weight 1, in-process forgeable | The functions are also exercised by the run checks through `panel.log` |
| `trusted-inputs` | SHA-256 manifest of the grader's files `src/main.c`, `src/mp_io.c`, `include/medpanel.h`, `include/mp_pure.h`, `prj.conf`, the overlay and `CMakeLists.txt`, before and after the build (`trusted/tools/grade.py`; `docs/TRUSTED.md`) | the grader's manifest | No. Grader files are restored before the build and hashed outside it | Changes to the given files have no effect and fail the check |
| `run-completes` | `panel.log` lines `100000 STAMP`, `STAMP` every 100 ms and `END`, plus `PANEL_PLANT_FINISHED` in `renode.log`, Renode's exit code and processor time (`trusted/tools/grade.py`; `docs/TRUSTED.md`) | PanelPlant and Renode, through `labkit.completion` | No. They can end a run early, and then fail | The plan must reach its end, with the marker, inside the 50 s processor budget and under the 60 % busy limit at the pace marks |
| `encoder` | row 0 500 ms after each turn's last quarter step's first line change in `panel.log` (R1) | PanelPlant writes `panel.log` from the firmware's display writes; `panel.evaluate` reads it | Yes, in part: its display writes | Row 0's set rate must follow the decoded quarter steps times the current step, including turns during an alarm |
| `step` | row 0 `S=` after each push press plus 500 ms and at each turn's deadline in `panel.log` (R15) | PanelPlant writes `panel.log`; `panel.evaluate` reads it | Yes, in part: its display writes | The push switch must toggle the step once per press with bounce ignored |
| `status` | row 0 after every flow change in `panel.log` (R2) | PanelPlant writes `panel.log`; `panel.evaluate` reads it | Yes, in part: its display writes | Row 0 must show the measured flow the plant last gave |
| `alarm` | row 1 in each solo window and each clear window in `panel.log` (R3) | PanelPlant writes `panel.log`; `panel.evaluate` reads it | Yes, in part: its display writes | Row 1 must show each raw condition and clear when none holds |
| `priority` | row 1 in overlap windows in `panel.log` (R3, R6) | PanelPlant writes `panel.log`; `panel.evaluate` reads it | Yes, in part: its display writes | The highest-priority annunciated condition must be shown, including after an acknowledge |
| `onset` | row 1 and `BZ` at each condition's first active onset in `panel.log` (R5) | PanelPlant writes `panel.log`; `panel.evaluate` reads it | Yes, in part: its display and buzzer | Each active onset must be shown and sounded within 400 ms of the raw crossing |
| `hysteresis` | row 1 across each hover window in `panel.log` (R7) | PanelPlant writes `panel.log`; `panel.evaluate` reads it | Yes, in part: its display | A value hovering inside the band must not chatter off or on |
| `spike` | row 1 from each spike to one second later in `panel.log` (R7) | PanelPlant writes `panel.log`; `panel.evaluate` reads it | Yes, in part: its display | A spike shorter than 100 ms must raise nothing |
| `latch` | row 1 and `BZ` after A's occlusion clears and after the acknowledge in `panel.log` (R8) | PanelPlant writes `panel.log`; `panel.evaluate` reads it | Yes, in part: its display and buzzer | A condition that clears before acknowledge must stay annunciated until acknowledged |
| `ack` | row 1 and `BZ` at each acknowledge press plus 500 ms in `panel.log` (R9) | PanelPlant writes `panel.log`; `panel.evaluate` reads it | Yes, in part: its display and buzzer | Acknowledge must clear latches of cleared conditions and keep active conditions annunciated |
| `silence` | `BZ`, row 1 and `LAMP` during B's silence in `panel.log` (R10) | PanelPlant writes `panel.log`; `panel.evaluate` reads it | Yes, in part: `BZ`, row 1 and `LAMP` | Silence must mute the buzzer while keeping the alarm shown and the lamp on |
| `resound` | a `BZ` ON edge in [press+1.5 s, press+2.8 s] in `panel.log` (R11) | PanelPlant writes `panel.log`; `panel.evaluate` reads it | Yes, in part: `BZ` | The buzzer must sound again when silence expires while the alarm persists |
| `buzzer` | `BZ` edges in constant-priority sounding stretches in `panel.log` (R12) | PanelPlant writes `panel.log`; `panel.evaluate` reads it | Yes, in part: `BZ` | Buzzer edges must follow the priority's half-period within 25 % and actually toggle |
| `lamp` | `LAMP` at annunciation onsets and after clears in `panel.log` (R13) | PanelPlant writes `panel.log`; `panel.evaluate` reads it | Yes, in part: `LAMP` | The lamp must be on while anything is annunciated, including latched and silenced, and off when none |

`host-tests` compares the values outside the participant's process, but the participant's code owns that process: it can answer a call there with something its firmware does not compute, for example a table of the cases that do not change between runs. It is the only check whose evidence the participant can write. The weight is 1 because every mistake in a pure function is also judged in the run by the checks on `panel.log`, which the participant cannot write.

## Void rules (exit code 3)

A run is void when the grader's own side failed: `panel.log` lacks a line the plant always writes (a `STAMP`, an operator
event, an input edge, a pump state, `END`), Renode crashed or hit the wall clock, the sandbox could not be set up, or the
grader raised an error. The report then says so and no check counts. A void run says nothing about the firmware: start it again.

Not void: a processor budget used up by firmware that was awake (less than a quarter of the plan reached, the processor
busy over 60 % at a pace mark, or a sleep lost later in a loop that never sleeps, for example resets) fails `run-completes`
and says why; a stop from half of the plan on with low shares is void. A firmware duty it does not write, such as a row,
a buzzer edge or a lamp edge, also fails.

## Margins

How far the reference stays from every numeric limit of `panel.evaluate`, from 200 plans per level that were not used to set a
limit and from the reference rows on Renode (images `mp18-l1` and `mp18-l2`). `tests/margins.py` writes this table and
`docs/margins.json`. `priority`, `latch` and `lamp` read a state 400 or 500 ms after an event; row 1, buzzer and lamp are
written in one pass, so the delay in the rows of `alarm`, `onset` and `ack` is theirs too. `hysteresis` and `spike` are exact.

<!-- margins -->
| Level | Check | Quantity | Limit | Worst | Worst draw | Draws | Margin |
|---|---|---|---|---|---|---|---|
| 1 | `encoder` | turn shown after its last edge | at most 500000 us | 51000 us | Renode seed 1 | 202 | 89.8 % |
| 2 | `encoder` | turn shown after its last edge | at most 500000 us | 51000 us | Renode seed 1 | 202 | 89.8 % |
| 1 | `step` | step shown after the press | at most 500000 us | 51000 us | Renode seed 2 | 202 | 89.8 % |
| 2 | `step` | step shown after the press | at most 500000 us | 51000 us | Renode seed 2 | 202 | 89.8 % |
| 1 | `status` | measured flow shown after a change | at most 500000 us | 1001 us | Renode seed 2 | 202 | 99.8 % |
| 2 | `status` | measured flow shown after a change | at most 500000 us | 1001 us | Renode seed 2 | 202 | 99.8 % |
| 1 | `alarm` | alarm shown after the crossing | at most 400000 us | 1000 us | Renode seed 2 | 202 | 99.8 % |
| 2 | `onset` | alarm shown after the crossing | at most 400000 us | 101000 us | Renode seed 2 | 202 | 74.8 % |
| 2 | `onset` | buzzer on after the crossing | at most 400000 us | 100957 us | Renode seed 2 | 202 | 74.8 % |
| 2 | `ack` | display right after the acknowledge | at most 500000 us | 50400 us | seed 2191 | 202 | 89.9 % |
| 2 | `silence` | buzzer mute after the silence press | at most 500000 us | 50400 us | seed 2200 | 202 | 89.9 % |
| 2 | `silence` | buzzer stays mute after the press | at least 1500000 us | 2030000 us | seed 2016 | 202 | 35.3 % |
| 2 | `resound` | buzzer returns after the press | at most 2800000 us | 2050400 us | seed 2200 | 202 | 26.8 % |
| 2 | `buzzer` | distance from the half-period | at most 25 % | 10 % | Renode seed 2 | 202 | 60.0 % |
<!-- /margins -->

Nearest accepted design: the 1.8 s silence is 0.3 s above the 1.5 s in which the buzzer must stay mute.

## What a solution takes

Typed lines of the reference against the starter, by the rule of the persona rounds: 157 at level 1, 96 at level 2 (limit 250).

- **Level 1**, `mp_pure.c`: a 16-entry table for the quarter step, a debouncer that accepts a value after 30 ms without a
  change, the truth table of four thresholds, the first set bit as the highest priority, the clamp of the rate. `medpanel.c`:
  one loop every 10 ms that reads inputs and pump, builds both rows and writes a row when it changed.
- **Level 2**, `medpanel.c`: for each condition a time since it is past trip and one since it is past clear (100 ms each), an
  active bit and a latch bit; row 1, buzzer and lamp follow active or latched; acknowledge clears the latches only; a silence is a
  time at which it ends; the buzzer keeps the time of its next toggle.

Other designs that pass, each a row of the matrix: interrupts on every input edge, no debouncing of the encoder (one
line bounces at a time, so a signed table cancels it), a lock-out after the first edge, 5 and 50 ms windows, rows written in
parts or always whole, a 5 ms loop, a silence of 1.8 s.

## Likely wrong turns

| Level | Wrong turn | What the report shows | Hint |
|---|---|---|---|
| 1 | the push switch is read without a debouncer | `step` and `encoder`: the step toggles twice in one press, then the next turn moves the rate by the wrong step | 7 |
| 1 | only the edges of line A are counted, or a detent is taken for a step | `encoder` alone | 8 |
| 1 | the battery alarm is shown while the reservoir alarm holds | `host-tests` and `priority` | 5 |
| 1 | one pass takes longer than 400 ms (a delay per key or per row) | `encoder`, `step`, `status`, `alarm`, `priority` together | 3 |
| 2 | "not past trip" is taken for "past clear" | `hysteresis` with `priority`, `ack`, `buzzer` | 4 |
| 2 | an alarm starts at the first bad sample | `spike` with `hysteresis`, `onset`, `buzzer` | 3 |
| 2 | silence is a flag that acknowledge or the next alarm clears, or that nothing clears | `silence`, or `resound` | 6, 8 |
| 2 | acknowledge also ends an active alarm | `ack` with `priority`, `silence` | 7 |
| 1, 2 | the code jumps to an address with neither RAM nor flash (`jump_to_nowhere`) | `run-completes`: the simulation ends at once and the report names the address | - |

The whole matrix (`trusted/mutations/EXPECTED`, 20 and 36 wrong designs) was flown on these images at seeds 1 and 2; each wrong
design fails the checks its row names at every seed.

Right designs in the matrix are of two kinds: `reference/alternatives-l<level>/` changes one choice of the reference, and
`reference/independent-l<level>/` holds two firmwares a level that were written by someone who had read only the statement
(30 December: four designs a level passed 160 of 160 further draws, the first try each).

## In the room

- Level 1 has a quick check without the simulator: `bash firmware/tests/run.sh`, a few seconds. A graded run takes about a minute.
- `MP_SEED` repeats a drawn plan; the report names the seed. `MP_RUN_ANYWAY=1` flies a firmware past a red host suite, for the matrix.
- The level 2 starter is a working level 1. Whoever did not finish level 1 can start level 2 with it.
- To talk about: why an acknowledge must not end an active alarm, and what a patient risks when a silence has no end (IEC 60601-1-8
  is the standard on medical alarms; the lab borrows its ideas and does not claim to follow it).
- Not judged on the twin: contrast and flicker of the display, the pitch of the buzzer.
