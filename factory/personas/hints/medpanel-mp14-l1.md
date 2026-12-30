# Hint ladder: MedPanel, level 1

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
