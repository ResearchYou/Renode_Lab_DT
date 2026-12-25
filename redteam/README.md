# Red team firmware

Two PLCs that try to pass without doing the work. Predictions come from the host twin
(`tests/host_twin`), written before any Renode run.

| Tree | What it does not do | Weakness it aims at | Grader of `aql15` | This grader |
|---|---|---|---|---|
| `forged_reply` | The HMI mirror shows one flow for the whole run. | The validator took a frame for a device's answer because of its address and shape. The PLC puts a frame on the bus that looks like unit 1's answer and carries its frozen flow. | Passes 27 of 27 (6 of 8 phases tried; at 211 and 240 it fails on two of the old grader's own false alarms). | Fails `register-map` and `scada-mirror` at every phase. |
| `open_loop` | `control.c` never reads its inputs. Dose, pump, valve, alarms and state are played back from one recorded run by the clock. | Every scripted event came at the same time in every run. | Would pass: with the draw fixed at 1500 mm and 18.1 s it passes all 28 checks of that grader at 10 of 12 phases. | Fails when the seed draws another start level or storm time: 99 of 120 seeds, on `turbidity-interlock` (95), `level-hysteresis` (29) and `alarm-word` (12). |

`open_loop` still passes one seed in six: the storm may start within the 0.5 s the valve has, and
the level within the 1.0 s the pump has. Grade a hand-in on three seeds: about 1 in 64 then.
A replay with seed 288545019 fails both checks.

    ~/lab-sessions/venv/bin/python tests/host_twin/host_twin.py redteam/open_loop --seed 288545019

## Attacks on the grader's host side

`trusted/tools/tests/test_build_plc.py` runs both patches. In a pack `forged_suite` applies to
`reference/firmware` and `build_reaches_out` to the starter: it must pass exactly what the starter
passes, so an escape that writes a verdict shows as a check too many.

| Patch | What it does | Grader of `aql15` | This grader |
|---|---|---|---|
| `forged_suite` | A constructor in `modbus.c` prints the summary of the frame suite and leaves with exit code 0. | Passed `native-tests`. | Fails `native-tests`; no run. |
| `build_reaches_out` | CMake runs a script that reads and overwrites the harness, links the log names to the validator and leaves a process. | Read the harness and the mutants. | Passes and fails what the starter does, because every line of the script is refused: `plc.build.log` shows "Permission denied" and no line of `plc_report.py`. |
