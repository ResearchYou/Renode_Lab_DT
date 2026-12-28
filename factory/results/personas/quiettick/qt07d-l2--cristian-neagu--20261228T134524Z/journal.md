# Journal of Cristian Neagu

## Block 1, start
Skimmed problem.md. Level 1 code is there; three student funcs are stubs. Filled in grid_change (next old instant becomes origin, swap period), sorted defer insert (strict > keeps arrival order for equal due), defer take. Added cmd 3 to parser. Tickless = y in app.conf. Rewrote app loop: timestamp frames in ISR, deferred queue + second timer, period cmd updates grid and answers. Might have latency bugs; let's compile-check first.
Result: check 38 of 38 PASS. Typing went to 90 lines (36 min) — oops, slower than I thought. Haven't run the twin yet. Feeling: optimism 4/5, tired 2/5.
Next: run-twin to see the real checks.
## Block 2, run 1 (~min 36)
Doing: pure tests all green, now first twin run to see what breaks.
Expect: maybe timing/deferred issues.
Result: 12/13 pass! Only deferred early by 213 us. Cause: I timestamped the last byte with the tick start, which is up to 500 us before the byte, so timer fires early.
Next: add one tick to due.

## Block 2, run 2 (~min 56)
Doing: due = m.tick + arg*2 + 1 (round up past the last byte's tick).
Expect: deferred within window.
Result: 29/29 PASS, all checks green! Good. Feeling: happy 5/5, tired 3/5 (2 a.m.).
Done.
BLOCK DONE

