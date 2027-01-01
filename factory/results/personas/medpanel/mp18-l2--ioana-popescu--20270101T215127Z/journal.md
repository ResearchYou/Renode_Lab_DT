# Journal of Ioana Popescu

## Block 1, before run 1 (~min 0)
Doing: read problem.md and the starter. The pure functions in mp_pure.c already look complete (debounce, quadrature, trip table, priority), so I left them alone. I added per-condition active/latch bits, a 100 ms qualification timer using the trip threshold when off and the clear threshold when on (source: problem.md "The conditions" and R7), latch set at onset, acknowledge clearing all latches, silence for 2.0 s while annunciated, buzzer toggling at H/M/L half-periods, and the lamp on annunciated. I rewrote on_key and the main loop in medpanel.c.
Expect: build and host-tests stay green; probably onset, hysteresis, spike, priority, latch, ack, silence, resound, buzzer, lamp should mostly pass on the first try, though I am not very sure about the buzzer toggling timing or whether my silence check on key press sees the alarm flags right.
Feeling: confidence 2/5, nervous 3/5. First time doing registers/timers without a library; the 10 ms loop and 100 ms check I copied from the starter's polling style.
Next: run-twin and read the first failing check.

## Block 1, after run 1 (~min 31)
Result: everything passed on the first run — 36/36 points, 17/17 checks green. I honestly expected at least the buzzer or the latch to fail; the 10 ms loop with absolute timestamps worked out, and the branch in mp_app that keeps qualifying timers per condition seems to have done the hysteresis and 100 ms minimum correctly. The buzzer toggling restarts after silence and follows the shown priority's half-period, and the lamp tracked annunciated.
Feeling: confidence 4/5, relief 5/5. Surprised it worked first try, a bit proud I did not need hints.
Next: none, task finished. I can stop here.
BLOCK DONE

