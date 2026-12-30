# MedPanel hint rows

Every hint in [hints.md](hints.md), the mutant of `trusted/model/panel.py` it is tied to, and what that mutant does on seeds 1 to 10 of the hint's level. "Failed 10/10" lists each check that fails on all ten seeds, as `check 10/10`, and "Passed 10/10" lists each check that passes on all ten seeds. `tests/test_docs.py` flies every row and asserts both columns.

| Level | Hint | Mutant | Failed 10/10 | Passed 10/10 | Symptom sentence |
|---:|---:|---|---|---|---|
| 1 | 1 | `silent` | `encoder` 10/10, `step` 10/10, `status` 10/10, `alarm` 10/10, `priority` 10/10 | `run-completes` | While nothing is displayed, every check of the run except `run-completes` is red. |
| 1 | 2 | `decode_reversed` | `encoder` 10/10 | `step`, `status`, `alarm`, `priority`, `run-completes` | `host-tests` prints `FAIL decode_cw_0_2: expected 1, got -1`: the two directions are swapped. |
| 1 | 3 | `loop_800ms` | `encoder` 10/10, `step` 10/10, `status` 10/10, `alarm` 10/10, `priority` 10/10 | `run-completes` | `encoder`, `step`, `status`, `alarm` and `priority` are all red although the rows look right: one pass of your loop takes too long. |
| 1 | 4 | `alarm_sticky` | `alarm` 10/10 | `encoder`, `step`, `status`, `priority`, `run-completes` | Only `alarm` is red: row 1 keeps an alarm after its condition has ended. |
| 1 | 5 | `priority_lowest` | `priority` 10/10 | `encoder`, `step`, `status`, `alarm`, `run-completes` | `host-tests` prints `FAIL priority_res_over_bat: expected 2, got 3`: battery was chosen although the reservoir alarm is more important. |
| 1 | 6 | `flow_stuck` | `status` 10/10 | `encoder`, `step`, `alarm`, `priority`, `run-completes` | Only `status` is red: `FLOW=` keeps an old value while the pump's flow changes. |
| 1 | 7 | `key_edge_nodeb` | `encoder` 10/10, `step` 10/10 | `status`, `alarm`, `priority`, `run-completes` | `step` and `encoder` are red together: one press of the push switch toggles the step several times, and the next turn moves the rate by the wrong step. |
| 1 | 8 | `edge_a_rising` | `encoder` 10/10 | `step`, `status`, `alarm`, `priority`, `run-completes` | Only `encoder` is red. |
| 2 | 1 | `silent` | `encoder` 10/10, `step` 10/10, `status` 10/10, `onset` 10/10, `priority` 10/10, `hysteresis` 10/10, `spike` 10/10, `latch` 10/10, `ack` 10/10, `silence` 10/10, `resound` 10/10, `buzzer` 10/10, `lamp` 10/10 | `run-completes` | Nine checks are red: `onset`, `hysteresis`, `spike`, `latch`, `ack`, `silence`, `resound`, `buzzer` and `lamp`. |
| 2 | 2 | `priority_lowest` | `onset` 10/10, `priority` 10/10, `hysteresis` 10/10, `ack` 10/10, `buzzer` 10/10 | `encoder`, `step`, `status`, `spike`, `latch`, `silence`, `resound`, `lamp`, `run-completes` | `host-tests` prints `FAIL priority_res_over_bat: expected 2, got 3`: `src/mp_pure.c` was right in the starter and was changed. |
| 2 | 3 | `min_duration_20` | `onset` 10/10, `hysteresis` 10/10, `spike` 10/10, `buzzer` 10/10 | `encoder`, `step`, `status`, `priority`, `latch`, `ack`, `silence`, `resound`, `lamp`, `run-completes` | `spike` is red, with `hysteresis`, `onset` and `buzzer`: an alarm appears although the value was past trip for only 50 to 70 ms. |
| 2 | 4 | `no_hysteresis` | `priority` 10/10, `hysteresis` 10/10, `ack` 10/10, `buzzer` 10/10 | `encoder`, `step`, `status`, `onset`, `spike`, `latch`, `silence`, `resound`, `lamp`, `run-completes` | `hysteresis` is red, with `priority`, `ack` and `buzzer`: an alarm ends while the value lies between clear and trip. |
| 2 | 5 | `buzzer_never` | `onset` 10/10, `latch` 10/10, `ack` 10/10, `resound` 10/10, `buzzer` 10/10 | `encoder`, `step`, `status`, `priority`, `hysteresis`, `spike`, `silence`, `lamp`, `run-completes` | `buzzer` is red, with `onset`, `latch`, `ack` and `resound`, which also listen to it. |
| 2 | 6 | `silence_never_resounds` | `onset` 10/10, `ack` 10/10, `resound` 10/10, `buzzer` 10/10 | `encoder`, `step`, `status`, `priority`, `hysteresis`, `spike`, `latch`, `silence`, `lamp`, `run-completes` | `silence` is green but `resound` is red: the buzzer stays quiet after the silence. |
| 2 | 7 | `no_latch` | `latch` 10/10 | `encoder`, `step`, `status`, `onset`, `priority`, `hysteresis`, `spike`, `ack`, `silence`, `resound`, `buzzer`, `lamp`, `run-completes` | Only `latch` is red: the alarm leaves by itself when the occlusion clears. |
| 2 | 8 | `silence_short` | `silence` 10/10 | `encoder`, `step`, `status`, `onset`, `priority`, `hysteresis`, `spike`, `latch`, `ack`, `resound`, `buzzer`, `lamp`, `run-completes` | Only `silence` is red: the buzzer is back before 1.5 s. |

## Mistake file

`decode_reversed` and `priority_lowest` are mistakes in `src/mp_pure.c`: the host suite stops the run before simulation, so the symptom names `host-tests` and its `FAIL` line, while the failed column is what `panel.py` fails if that policy still runs. Every other mutant named above is a mistake in `src/medpanel.c`, except `silent` (both files left as the stubs). In the level 2 starter `mp_pure.c` is already complete, so breaking it is how `host-tests` turns red.

The untouched level 2 starter has no variant name in `panel.py`: row 2 hint 1 uses `silent` for the flown checks and quotes the starter's measured row from `docs/MEASUREMENTS.md`.