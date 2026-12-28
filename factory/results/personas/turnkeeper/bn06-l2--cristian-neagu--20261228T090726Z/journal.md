# Journal of Cristian Neagu

## Block 1, run 1 (~min 4)
Did: wrote tk_next_address (increment mod 16, skip self) and tk_slot_us (500000 + 10000*self) (source: problem.md table).
Expect: host tests pass, level 1 checks mostly green, new L2 checks red.
Result: host 24/24, 13/22 checks pass. L1 passes except `ignores`/`turn` in one place: token 6 at 1230020, I sent like a token retry? Actually starter at 1230036 maybe duplicate due slow point? New L2 checks all red as expected. Score 29/55.
Feeling: confidence 4/5, frustration 1/5. Both pure functions took one try; now the big rewrite of turnkeeper for timers, retries, search and deferred replies.
Next block: write the level 2 state machine in turnkeeper.c, with worker threads for slow reads.

## Block 2, run 2 (~min 36)
Did: rewrote turnkeeper.c with a timed state machine (token retry 28ms, search polls, persistent poll every 50 tokens, lost-token at tk_slot_us, sole-mode polling every 100ms, worker pool for slow point reads, Reply Postponed). Copied value_of/send/outbox logic from starter.
Expect: build and host tests pass, most L2 checks green; maybe search start address off.
Feeling: confidence 3/5, frustration 2/5. Long file, lots of state flags; easy to mess up a transition.
Result: 55/55, all 22 checks green on the first full run! retry/search/new-master/lost-token/postponed/deferred/sole/poll-rate/turn all fixed.
Feeling: confidence 5/5, frustration 1/5. Fast loop, report gave exact failing times. Nice.

BLOCK DONE

