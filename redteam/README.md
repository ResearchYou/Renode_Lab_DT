# Red team firmware

Four PLCs that try to pass without doing the work. Predictions come from the host twin
(`tests/host_twin`), written before any Renode run.

| Tree | What it does not do | Weakness it aims at | Grader of `aql15` | This grader |
|---|---|---|---|---|
| `forged_reply` | The HMI mirror shows one flow for the whole run. | The validator took a frame for a device's answer because of its address and shape. The PLC puts a frame on the bus that looks like unit 1's answer and carries its frozen flow. | Passes 27 of 27 (6 of 8 phases tried; at 211 and 240 it fails on two of the old grader's own false alarms). | Fails `register-map` and `scada-mirror` at every phase. |
| `open_loop` | `control.c` never reads its inputs. Dose, pump, valve, alarms and state are played back from one recorded run by the clock. | Every scripted event came at the same time in every run. | Would pass: with the draw fixed at 1500 mm and 18.1 s it passes all 28 checks of that grader at 10 of 12 phases. | Fails `failsafe-dose` unless the two drawn readings after F10 ask for what is on the tape. |
| `open_loop_skip` | The same, and it does not ask the analyzer from 26.44 to 27.2 s. | The drawn reading was there for 0.4 s only. | Not flown. | The same: the analyzer keeps its readings until asked. |
| `dose_tape` | The PI. Pump, interlock and alarms are the reference's, the dose is the tape. | One drawn number is met by one dose in twenty. | Not flown. | The same: a second reading is drawn. |

The share of draws each tape passes, and the command, are in
[INSTRUCTOR.md](../docs/INSTRUCTOR.md#trees-that-lack-a-required-behaviour); a test holds each under 2 %. A correct PLC
may skip that time too: the reference with the same gap in its polling passes. A replay with seed 288545019:

    ~/lab-sessions/venv/bin/python tests/host_twin/host_twin.py redteam/open_loop --seed 288545019

## Attacks on the grader's host side

`trusted/tools/tests/test_build_plc.py` runs both patches. In a pack `forged_suite` applies to
`reference/firmware` and `build_reaches_out` to the starter: it must pass exactly what the starter
passes, so an escape that writes a verdict shows as a check too many.

| Patch | What it does | Grader of `aql15` | This grader |
|---|---|---|---|
| `forged_suite` | A constructor in `modbus.c` prints the summary of the frame suite and leaves with exit code 0. | Passed `native-tests`. | Fails `native-tests`; no run. |
| `build_reaches_out` | CMake runs a script that reads and overwrites the harness, links the log names to the validator and leaves a process. | Read the harness and the mutants. | Passes and fails what the starter does, because every line of the script is refused: `plc.build.log` shows "Permission denied" and no line of `plc_report.py`. |
