# Hint ladder: MedPanel, level 2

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
