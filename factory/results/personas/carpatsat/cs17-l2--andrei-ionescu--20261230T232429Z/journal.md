# Journal of Andrei Ionescu

## Block 1, run 1 (~min 0)
Read all the starter sources first, then skimmed problem.md. Straightforward: three files, level 2 modules. Zephyr devicetree/west don't even show up, just C.
Wrote all three in one go (like I'd do at work):
- planner.c: fixed reported-charge threshold with hysteresis, on at 67.0 %, off at 65.0 %, off in eclipse (source: problem.md energy planning, fixed threshold reserve 2..10).
- record.c: both MRAM copies written with same incremented generation and CRC-32 over first 12 bytes; load picks valid higher generation, A on tie.
- fault.c: 3 consecutive EPS reports > 4.0 W -> payload off 2050 ms; rate silence 500 ms while ADCS on -> off 1000 ms, reset timer.
Expect: native tests green, bench maybe issues to debug.
Result: 34/34, 16/16 checks, all green first try. Host suite 104/104. R11 worst 51.79 % (limit 44), R12 88.7 % of best, R14 latch cleared in 22 ms, R15 539 ms.
Feeling: confidence 5/5, frustration 1/5. Honestly the only surprises: none, the threshold/hysteresis and two-copy write are standard practice. Fine, the energy numbers in the statement did the hard part for me.
Next: nothing to fix. Would have liked a real Zephyr build/devicetree exercise, this was mostly plain C with a wrapper.
BLOCK DONE

