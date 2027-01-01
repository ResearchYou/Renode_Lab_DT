# Journal of Cristian Neagu

## Block 1, start (~min 0)
Read problem.md and the firmware starter. Five pure functions in ss_pure.c are stubs, slidestage.c is empty. The formulas are all given in the table, so I'll just type them in and run the host tests.
Result: check passed 24/24 first try. Good, host-tests should be green.
Then wrote slidestage.c: busy-wait per step using ss_now_us (statement says thread per step is accepted, no need to wrestle Zephyr timers). Enable off between moves, wait 20 ms before reversal, schedule intervals from ss_move_shape/ss_interval_us (source: problem.md "The timer" and "Where to start"). Expect position/no-loss/enable/deadline maybe green, but I typed a lot so this block is long.
Feeling: confidence 4/5, tired already.
## Block 1, run 1
Result: 23/23, all 12 checks green on the first twin run. Done.
Feeling: great, 4/5, the busy-wait loop worked and I can go back to pizza. Host tests + one run and it's over.

BLOCK DONE