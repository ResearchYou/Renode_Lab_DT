# Journal — Ioana Popescu

## Block 1 (~min 0-10)
Doing: Read problem.md once top to bottom. It feels long, lots of tables. Started with section "The pure functions" (source: problem.md "Where to start" step 1). Wrote the five functions in mp_pure.c: debouncer with 30 ms window from first change, quadrature table from example E1, thresholds from "The conditions" table, priority in order 0..3.
Expect: host tests pass.
Feeling: confidence 3/5, frustration 2/5. Those masks/uint types are still a bit strange to me.
Result: check passed all 21 cases. Good.
Next: write mp_app to display both rows, debounce push, decode encoder, sleep 10 ms.

## Block 1 (~min 15-20)
Doing: wrote medpanel.c with row0 RATE/FLOW/S and row1 alarm via mp_alarm_true/mp_priority, polling every 10 ms with mp_sleep_us.
Expect: build ok, run-completes, hopefully most checks green.
Feeling: confidence 2/5, frustration 3/5 — I had to squeeze lines because I typed too many at once (source: typing-left said 58 of 50). Nu inteleg why my compact lines count the same.
Result: run 1: 11/17. Build, host-tests, run-completes, status, alarm, priority GREEN. encoder and step RED: at t=2s rate=64 expected 100, step stayed 1 after push press.
Feeling: confidence 2/5, frustration 3/5. I looked at panel.log IN lines (source: output/panel.log) and saw push goes 1 at 600000, bounces to 0, back to 1, then release at 900000. My code sets step = out ? 10 : 1 on every debounced change, so release toggles it back to 1! I need to toggle only when the debounced push becomes 1. That would explain both rate=64 (step was 1, 4 steps from 60 = 64) and step=1.
Next: in block 2, change line 16 to only toggle on press and rerun.
BLOCK DONE

## Block 2 (~min 40)
Doing: changed the push handling so the step only toggles when debounced value becomes 1 (press), not on release (source: output/panel.log IN 4 lines). One line rewritten.
Expect: step toggles to 10 at ~930 ms, rate after turn at 1.2s becomes 100; encoder and step green.
Feeling: confidence 3/5, frustration 2/5.
Result: run 2: 17/17, all 9 checks green! encoder, step fixed. Feels great — the only real bug was toggling on release instead of press.
Feeling: confidence 5/5, frustration 1/5.
Next: done.
BLOCK DONE