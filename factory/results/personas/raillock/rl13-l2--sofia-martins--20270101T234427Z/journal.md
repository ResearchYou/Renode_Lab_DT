# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md twice. This level 2 is about time rules, so I wrote the inequalities before touching code:
- Debounced free for section s: raw circuit must read 1 continuously for >= 1.0 s. If it ever reads 0, reset the timer. Free from boot counts only from t=1.0 s.
- Release of a held route section: section occupied since the set (seen bit), debounced free for >= 1.0 s, and (if it is the first section) the next route section is occupied raw. Release due 1.0..1.5 s after the circuit last turned free; aim around 1.25 s.
- Cancel: answer accepted at once. No train in approach -> clear signal and panel bits within 100 ms. Train in approach -> signal red within 100 ms, keep route locked 8.0..8.5 s after cancel; if train enters the first section, stop counting the cancel lock and release behind it under the release rule. Approach is read raw, not debounced.
- Aspect, drive, approach read raw `rl_tc`; acceptance and release use the debounced free mask.

Wording things I noted:
- "due", "allowed", "proved", "flicker", "point loss" are defined; I had to look up "aspect" and "debounce" in the Terms table.
- Example E7 seems inconsistent with the route table: route 6 owns T1 and AW (bits 1 and 0 -> mask 3), but E7 prints `LOCKS mask=7` then `mask=4`. Mask 7 includes M and clearing to 4 would leave M, which is not route 6. I will follow the route table and ask the TA if it matters.
- "The route's train" in R6 is not defined by an id; I assume it means the train that occupies/entered this route's first section after the route was granted.

Plan for this block: implement only the per-section free timer and section-by-section release (R6/R13) first, keep level 1 behavior otherwise, then run the twin to see which checks move.

## Block 1, before run 1 (~min 18)
Doing: added `free_since[6]` timers in `read_inputs` and an `avail` debounced free mask in `struct inputs`; changed set acceptance to use `avail`; replaced whole-route release with independent first/last section release using `seen`, `avail`, and raw occupancy of the next section.
Expect: release and debounce should turn green; lock/grant/aspect should stay green; cancel still red because not implemented yet.
Feeling: confidence 2/5 (C bit masks still make me double-check), frustration 2/5 (E7 mask mismatch).
Next: run-twin and read output/results.json.

## Block 1, after run 1 (~min 22)
Result: build, host-tests (1377/1377), trusted-inputs, aspect, lock, grant green. Still 11/30. Run also failed run-completes (ended at 120.1 s cap) and safety (train 1 never reached destination), because cancel request 4 was answered refused and the scenario got stuck. Release/debounce/points were "not shown": no route was given back behind its train, and no point was driven until detection came.
Feeling: confidence 3/5 for the debounce/release equations, frustration 3/5 that refusing cancels blocks the whole scenario so I cannot see the release checks yet.
Next block: implement cancel (always accept, immediate clear when approach free, 8.0..8.5 s lock when approach occupied, release behind train if it enters).
## Block 2, before run 2 (~min 8)
Doing: in `handle_request`, answer every cancel accepted; if the route is set and the approach circuit (AW for 1,2; AE for 3,4; M for 5,7; L for 6,8) reads 0, switch it to a new `CANCELLED` state and remember the cancel time; otherwise give it back at once. In `step_route`, a cancelled route gives back at 8.25 s after cancel (middle of 8.0..8.5), or leaves the cancel lock and becomes `PASSED` as soon as the first route section is occupied, so R6 release takes over. Also refuse a set request while its point is being driven. Signal turns red because only `PROVED` can be green.
Expect: cancel check green, run reaches the end, release/debounce/points get shown.
Feeling: confidence 3/5; the E7 mask mismatch still bothers me but route table is clear.
Next: run-twin.

## Block 2, after run 2 (~min 24)
Result: 30/30, 13/13 checks passed. run-completes, answers, safety and cancel turned green; release, debounce and points also passed. Fixed 4, broke 0.
Feeling: relieved, confidence 5/5. The route table was right and the E7 mask=7 line seems to be a typo in the example; I never needed a hint. The section-by-section release and 8.25 s cancel lock worked on the first try.
Next: session passed; write feedback.
BLOCK DONE

