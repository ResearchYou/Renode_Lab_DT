# Level 1

## Hint 1: where to start
Both files are stubs: `host-tests` is red and nothing is simulated. Write the five functions of `src/mp_pure.c` first. `bash firmware/tests/run.sh` checks them in seconds. Then write `mp_app` as one loop: read the inputs, read the pump, build both rows, write a row when its text changed, sleep. While nothing is displayed, every check of the run except `run-completes` is red.

## Hint 2: the decoder signs
`host-tests` prints `FAIL decode_cw_0_2: expected 1, got -1`: the two directions are swapped. The clockwise order of the states is 0, 2, 3, 1 and back to 0. One place forward is +1, one place back is -1, and everything else is 0. A table of 16 entries, indexed by the old and the new state, holds every case (R4).

## Hint 3: the loop period
`encoder`, `step`, `status`, `alarm` and `priority` are all red although the rows look right: one pass of your loop takes too long. The tightest limit is 400 ms (R3), and input changes between two passes are lost. A pass every 10 ms is enough. Wait with `mp_sleep_us`. A loop that waits by reading the clock is stopped and `run-completes` turns red.

## Hint 4: an alarm that stays
Only `alarm` is red: row 1 keeps an alarm after its condition has ended. At level 1 the alarm row has no memory (R3). On every pass, ask `mp_alarm_true` about all four conditions with the newest pump reading and build row 1 again, also when the answer is `ALARM NONE`.

## Hint 5: the priority order
`host-tests` prints `FAIL priority_res_over_bat: expected 2, got 3`: battery was chosen although the reservoir alarm is more important. The indexes 0 to 3 are already in order of importance, and a tie goes to the earlier one (R3). So the answer is the first index that is true, and -1 when none is.

## Hint 6: the measured flow
Only `status` is red: `FLOW=` keeps an old value while the pump's flow changes. The set rate and the measured flow are two different numbers (R2). Read the pump with `mp_pump_read` on every pass, and compare the whole new row with the row last written: a change of any field must lead to a write.

## Hint 7: the push switch bounces
`step` and `encoder` are red together: one press of the push switch toggles the step several times, and the next turn moves the rate by the wrong step. Give the push line its own `struct mp_debounce`. Toggle once, when the accepted value goes from 0 to 1, and do nothing when it goes back to 0 (R15).

## Hint 8: lost or extra quarter steps
Only `encoder` is red. In `panel.log`, `EV turn 1 4` means that `RATE=` must grow by four times the step. Usual causes: only changes of line A are counted, the previous state is not updated after each change, or turns are ignored while an alarm is shown. Every change of either line goes through `mp_decode_step` (R1).

# Level 2

## Hint 1: where to start
The starter already solves level 1. Nine checks are red: `onset`, `hysteresis`, `spike`, `latch`, `ack`, `silence`, `resound`, `buzzer` and `lamp`. Keep two separate facts for each condition: active, from the value and the 100 ms, and latched, from onset to acknowledge. Row 1, buzzer and lamp all follow the same question: is the condition active or latched? Work in the order of "Where to start".

## Hint 2: the solved functions
`host-tests` prints `FAIL priority_res_over_bat: expected 2, got 3`: `src/mp_pure.c` was right in the starter and was changed. Put it back. The new rules belong in `src/medpanel.c`. `mp_alarm_true` knows only the trip thresholds, so compare with the clear thresholds in a function of your own. `mp_priority` stays useful: give it the annunciated conditions instead of the raw ones.

## Hint 3: short spikes
`spike` is red, with `hysteresis`, `onset` and `buzzer`: an alarm appears although the value was past trip for only 50 to 70 ms. A condition becomes active after 100 ms past trip without a break (R7). For each condition, store the time at which the value first asked for a change, and forget it as soon as the value stops asking. The same 100 ms holds for becoming inactive.

## Hint 4: the band between the thresholds
`hysteresis` is red, with `priority`, `ack` and `buzzer`: an alarm ends while the value lies between clear and trip. An inactive condition looks only at trip, an active one only at clear (R7). Between the two nothing changes, so "not past trip" is not the same as "clear".

## Hint 5: the buzzer
`buzzer` is red, with `onset`, `latch`, `ack` and `resound`, which also listen to it. The buzzer goes on in the pass in which an alarm starts (R5) and then toggles at the half-period of the priority on row 1 (R12). Store the time of the next toggle and compare it with the clock on every pass. Do not sleep for a half-period: the encoder would wait too.

## Hint 6: the end of a silence
`silence` is green but `resound` is red: the buzzer stays quiet after the silence. A silence is a time, not a state that a key ends. Store when it ends, compare on every pass, and when it is over while something is still annunciated, turn the buzzer on at once and continue the pattern (R11).

## Hint 7: the latch
Only `latch` is red: the alarm leaves by itself when the occlusion clears. An alarm that nobody has acknowledged must stay, with display, lamp and buzzer (R8). Set the latch when the condition becomes active. Only the acknowledge key clears it, never the value. Clear all four latches at once: what is still active stays annunciated without its latch (R9).

## Hint 8: the length of a silence
Only `silence` is red: the buzzer is back before 1.5 s. A silence lasts 2.0 s from the press, and a new press starts the 2.0 s again (R10). `mp_now_us` counts microseconds, so 2.0 s is 2000000. Neither an acknowledge nor the next toggle of the pattern ends the silence. Row 1 and the lamp show the alarm throughout.
