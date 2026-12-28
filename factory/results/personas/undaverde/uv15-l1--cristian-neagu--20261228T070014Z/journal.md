# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed the problem and starter. Pure functions look like quick wins: clearance is width/12 rounded up (10x clock), phase tables straightforward. Wrote seq.c and plan.c, compact switch tables. Haven't touched control.c yet.
Expect: quick check passes.
Result: native check 8/8 green. Typing was 57 lines so this block already counts ~23 min. Fueled enough to stop here and write the control loop next block with full typing allowance.
Feeling: confidence 4/5, frustration 1/5. Quick check green is nice, but the real grading is the four-controller sim, and the control loop is the whole thing.
Next: control.c - startup flash, all red, plan cycle, button debounce and pedestrian phase.
BLOCK DONE

## Block 2, run 1 (~min 23)
Doing: wrote control.c with startup yellow flash 1.2 s, all-red 0.4 s, then absolute-scheduled main/cross phases. Button edges debounced by 30 ms timestamp gap, takes one pending press at AR_MAIN->G_CROSS. PED walk 300 ms then flashing clearance, carried across CROSS yellow/all-red.
Expect: build and host tests green; maybe startup, cycle, no-dark green. Pedestrian may be off because I only look at pending at the phase boundary.
Feeling: confidence 3/5, frustration 2/5. The event loop got messy fast and I had to delete comments/blanks to stay under the typing allowance.
Result: 15/18, everything green except pedestrian. Log shows controller 0 got two presses in the same MAIN green (18.742 and 19.724); I only consume one at the G_CROSS transition, so the second misses the one-cycle deadline by ~0.9 s.
Next: serve extra pending presses later in the same CROSS green while there is room before MAIN green. Added that check at the end of the loop.
Expect: pedestrian green.
Result: run 2 still red on ped; I noticed the `continue` skipped my new pending check when clearance ended before CROSS green ended. Wrapped the switch instead.
Result run 3: now walks are almost right but every controller has one fewer walk than presses (e.g. 3 walks for 4 presses). I think my two back-to-back walks have no PED red gap between them, so the grader merges/ignores the second one. Need a short PED red gap before starting a second walk.
Feeling: confidence 2/5, frustration 4/5. The lamp timing itself is solid (conflict/order/cycle/no-dark all green), only the ped state machine is being annoying. At least typing stayed at 94/100 this block.
Next: add a small red gap between consecutive pedestrian phases in the same CROSS green.
BLOCK DONE

## Block 3, run 4 (~min 60)
Doing: added a 50 ms PED-red gap (`next_walk = now + 50`) before a second pedestrian phase in the same CROSS green, and included that time in the loop's next-event min.
Expect: each press now gives its own distinct walk; pedestrian check goes green.
Feeling: confidence 4/5, frustration 2/5. Only one check left and it is just a missing red gap between back-to-back walks.
Result: 18/18, all checks green. Pedestrian: walks after at most 0.94 cycles, walk and clearance both off by 0.4 ms. Done.
Feeling: confidence 5/5, frustration 1/5. That red gap was the whole bug; the quick check/run loop was fast enough to keep iterating at 2 a.m. The biggest annoyance was the typing-line meter charging me 38 minutes for a 100-line control rewrite.
Next: none, passed.
BLOCK DONE

