# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed the problem, mostly looked at examples E1-E4. It looks like the easy part is just 4 little Python-style functions: conflict from shared sections, point need, admits, aspect. Wrote them from the route table.
Expect: host tests in `check` green.
Result: 24 passed, 0 failed! First try green on the pure functions. Had to rewrite my first version because the block line counter said 53 lines (oops, too much copy from the table), compacted the arrays and it dropped to 18.
Feeling: confidence 4/5, frustration 1/5. This part is like Codeforces easy A. The C array declarations are weird but the tests told me it worked.
Next: write the loop part, `raillock.c`, but it looks way more hardware-ish. Only a few typed lines left this block, so start next block.

BLOCK DONE

## Block 2 (~min 20)
Started `raillock.c`: state arrays, start outputs/LOCKS 0, scan reads track bits and answers set requests (accept if admits and no conflict, else refuse). Still missing drive/signal/release part.
Expect: not runnable yet, next block finishes it.
Feeling: confidence 3/5, frustration 2/5. 35 lines this block already over my 20 pace, ugh, but it's mostly arrays. The request part looks like Python dict state.

BLOCK DONE

## Block 3 (~min 48)
Added per-held-route loop: track passed/occupied, turn point drive on only if needed and section free, turn off on detection, timeout 6 s -> RL_FAILED. Still need release, signal and sleep lines.
Feeling: confidence 3/5, frustration 3/5. 28 lines again, this stupid block counter punishes every line. Driving logic copied from the level 1 snippet.

BLOCK DONE

## Block 4, run 1 (~min 71)
Finished signal/release/locks/sleep in `raillock.c`. Expect some checks green on first twin run, probably not all: release or grant timing might be off.
Feeling: confidence 3/5, frustration 2/5. Moving the point only when section free and releasing after last section looked occupied then free; not sure the train logic matches.
Result of run 1: 17/24. Host/build/answers/points/lock/release/grant all green. Failed aspect because SW flickered green/red every scan while T1 occupied, and train 2 stuck so release/safety/run-completes failed (run hit 120 s cap). Looked at rail.log and saw SW pulsing even before a train came. My `sig` array was missing an entry: {0,0,1,2,3,4,5} has only 7 values! So route 8's signal index defaulted to 0 (SW). Fixed to {0,0,0,1,1,2,3,4,5}.
Expect: SW no longer flickers, trains move, all checks green maybe.

## Block 4, run 2 (~min 74)
Result: 24/24, all 11 checks PASS! The sig array fix was the whole problem. Fixed 3 checks from run 1, none broken.
Feeling: confidence 5/5, frustration 1/5. Genuinely surprised the hardware part worked; the pulse was just a missing array value, classic off-by-one. Cool sim, the rail.log was actually readable once I grepped the signal lines.
Next: nothing, passed.

BLOCK DONE