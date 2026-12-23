# AquaLine persona rounds

Usability tests of the AquaLine water-plant PLC (`stm32f4-multi/aqualine`) with DeepSeek
personas; method in `../../../personas/README.md`. Rounds 1 and 2 (2026-12-15 and 12-16,
seven personas each, all passed) were lost in the wipe; their run counts are in
`../RECOVERED-ROUNDS.md`.

## Round 3: full level on `aql10` (2026-12-23 11:38Z)

Image `renode-lab/aqualine:aql10` (aqualine 4f26b51). Six personas, 150-minute sessions in
30-minute blocks, the scenario's eight hints, native check `firmware/tests/run.sh`, FEP
DeepSeek V4.1 Flash from relay. Directories `aql10--*`. A pass is 22 of 22 checks.

| Persona | Clock minutes | Lines | Blocks | Runs (checks of 22) | Hints | Difficulty | SUS | NPS | End |
|---|---|---|---|---|---|---|---|---|---|
| Ana Georgescu | 40 | 161 | 1 | 22 | 0 | 3 | 75.0 | 8 | passed, run 1 |
| Andrei Ionescu | 45 | 156 | 1 | 22 | 0 | 2 | 72.5 | 7 | passed, run 1 |
| Cristian Neagu (novice) | 66 | 164 | 1 | 22 | 0 | 2 | 75.0 | 8 | passed, run 1 |
| Darius Stan (novice) | 148 | 148 | 1 | 21, 22 | 0 | 2 | 67.5 | 8 | passed, run 2 |
| Ioana Popescu (novice) | 129 | 147 | 3 | 18, 18, 21, 22 | 0 | 3 | 77.5 | 8 | passed, run 4 |
| Sofia Martins | 111 | 151 | 3 | 18, 18, 21, 22 | 0 | 3 | 77.5 | 7 | passed, run 4 |

Six of six passed without a hint, mean SUS 74.2, about 150 changed lines each: the four
control functions of `control.c`. Only one persona used the native check, and only once: it
tests CRC and frames, which the starter already has, so it tells a participant nothing about
their own code.

Claims checked against the code (aqualine 4f26b51):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| "The Modbus layer is already done for you; you write four C functions" | Andrei, Cristian, Darius | **Real, and it contradicts the manifest**: the only open TODOs are the four in `firmware/src/control.c` (the three `TODO` marks in `modbus.c` label finished code), the starter fails only the four control checks, yet three of the seven learning goals in `scenario.yaml` are about implementing Modbus framing, poll scheduling and bus fault recovery | aql-11: make the manifest say what this level teaches (control on top of a given bus layer; reading bus evidence). A bus level with `modbus.c` and the scheduler stubbed is a separate level to specify |
| No native test covers the control functions; every try costs a two-minute twin run with no progress output | Cristian, Andrei, Ioana | Real: `firmware/tests` holds `test_modbus.c` only | aql-11: host tests for the four control functions (sample cases from the statement, not the grader's), run by `firmware/tests/run.sh` |
| Fixed-point `_x100` units and where the 190 mL/h base dose enters the PI formula | Darius, Ioana | Real: both lost a run or ten minutes on units | aql-11: one worked PI step with numbers in the statement and the units next to the constants |
| What `control_level` must output when `level_valid` is false is not stated | Sofia | Real: lines 83 and 153 use the flag, no line says what to do without it | aql-11: one sentence (and it must match what the validator accepts) |
| "The analyzer is not valid" for plant state 3: `!cl_valid` or analyzer offline? | Sofia | Real ambiguity in the wording | aql-11: name the field |
| Anti-windup is described only as "stop the integrator from winding up" | Sofia, Ana | Real | aql-11: the condition as one line |
| `poll-coverage` detail `u1 69/17` does not say which number is which; `failsafe-dose` `4/15 samples off 180` | Ana | Real: details of `plc_report.py` | aql-11: label them, print the first failing sample with time and both values |
| A check passes while its detail shows a failing sample (`scada-mirror`) | Cristian | Real by design (a tolerance on the count); the report does not say so | aql-11: put the allowance in the detail |
| PLC, RS-485, coil, holding register, clearwell are not in the glossary | Sofia | Real | aql-11: glossary lines |
| `renode/README.md` talks about RP2040 legacy scripts | reviewer, from the extracted surface | Real: line 35; the scripts are gone | aql-11: remove the sentence |
| "Does not teach Zephyr" | Andrei | The persona's own goal, as in YubiKey | none |

What this says about the lab: usable and well liked (NPS 7-8), but the level the image ships
is a control exercise, not the Modbus exercise its manifest describes. That is the thesis-relevant
finding of this round: the checks cover the bus behaviour (22 checks, 18 of which the starter
already passes), so the score says little about what the participant did.
