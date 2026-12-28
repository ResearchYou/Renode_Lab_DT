# Journal of Darius Stan

## Block 1 (~min 0-20)
Wrote tk_next_address and tk_slot_us. check = 24/24. Starter twin 26/55. Took all 6 hints. Pending+worker started.

## Block 2 (~min 20-59)
State enum/timers, send_one, TK_POSTPONED + worker thread, pass_token 27ms retry deadline.

## Block 3 (~min 59-90)
next_gap gap poll rotation, use_token counts 40 tokens then polls next gap address.

## Block 4 (~min 90-129)
timeout(): retry once, search 15 addresses, lone ticks.

## Block 5 (~min 129-152)
Finished handle POLL_REPLY and tk_run with one deadline wait per loop.
Result: run 2 passed 55/55 checks, 22/22, verdict=pass. Everything went green first try, even the timing ones. Seed 123400135. idle 2%.
Feeling: confidence 5/5, very relieved, honestly surprised the big state machine compiled and passed in one shot. Cool sim tho.
Done.

BLOCK DONE