# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the whole problem once. Still a bit nervous about the register/bit stuff, but the route table is clear. I wrote the four pure functions in `rl_pure.c` using a table of owned sections (masks 6, 10, 20, 24, 3, 3, 48, 48). For `rl_aspect` I check route 0 is red, the owned bits are free, and only the needed point's detection bit.

Expect: host tests green.
Result: all 24 sample tests passed. But `check` says I typed 47 lines this block, which will cost ~37.6 minutes — I should have spread it out. I still have `raillock.c` to write, so I'll start that next block.
Feeling: confidence 4/5, a bit annoyed at the typing-time cost.
Next: write `raillock.c` (state per route, drive, timeout, green, release).

BLOCK DONE

## Block 2, first run (~min 78)
Wrote `raillock.c`: one held flag per route, drives only to the needed direction while the point section is free, timeout at 6 s answers `RL_FAILED`, green only if `rl_aspect` and not passed, release after the last section goes occupied then free. It took 50 typed lines, so this block costs 40 minutes — I didn't expect the code to be so long.
Expect: some checks green, maybe a bug on first run.
Result: 24/24, all checks passed on the first twin run! The host cases were 1377/1377 too. I am surprised, I thought something with the release or the timeout would fail.
Feeling: confidence 5/5, relief 2/5 (the typing-time limit made me rush the layout), overall happy.
Next: done. I should write the feedback.

BLOCK DONE