# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md completely once and the three empty module stubs plus main.c, modes.c, crc32.c, obc_bench.h.
Notes:
- Planner: predictive "payload off" kind, reserve 20, hysteresis 2 points. Worst-case 7.6 Wh and 1.66 W base+ADCS. No payload outside sun.
- Record: both copies written with the same new generation/state/CRC before returning; load checks CRC and picks newest (A on tie). Static generation restored from load, zeroed when both invalid.
- Fault: 3 consecutive EPS reports > 40 (0.1 W), off 2000 ms; count resets on <= 40 so 2-report inrush is safe. ADCS silence 500 ms while switch on, off for 1000 ms, restart timer on release.
Wrote all three files (~100 lines, within 160 allowance, above 80 pace).
Next: run-twin to see host suite and bench.

## Block 1, run 1 (~min 27)
Doing: first run of all three modules.
Result: host 104/104 PASS, build PASS. Bench 14/16: energy-floor 60.1% (limit 44), payload-yield 58.7% (limit 30), both cuts PASS, latch-up PASS. Failures: R15 ADCS off only 100 ms and no rate after re-enable; R3 rate=0 in HK at 103-108 s (ADCS presumably left off/not recovered).
Diagnosis: my fault.c cleared the ADCS off window as soon as the board's true switch bit went off (which is the effect of my own request), so I released after ~100 ms instead of 1 s. Keep the off timer running even while the reported switch bit is 0.
Feeling: confidence 4/5, annoyance 1/5 at my own state machine; the rest is solid.
Next: fix the ADCS window logic and rerun.

## Block 1, run 2 (~min 34)
Doing: keep the ADCS 1000 ms off window running while the board's true switch bit reflects my own off request; only restart the silence timer when the window expires.
Result: 34/34 checks PASS, host 104/104. Energy floor 60.06% (limit 44), yield 60% (limit 30), cuts PASS, latch-up PASS, ADCS recovery 528 ms (limit 800), R3 PASS.
Feeling: confidence 5/5, satisfied. Done in 2 runs and ~34 minutes, no hints.
Mentor notes (realism / teaching):
- The twin itself behaved plausibly; the one place real hardware differs is that transitions are immediate in bench time and there is no CAN bit-time/arbitration noise, and the ADCS model answers 0.45 s after re-enable, which is convenient.
- Students will struggle most with R15 state semantics: the true switch bit goes off as a consequence of the OBC's own fault request, so naively gating the off timer on that bit releases it after one report (~100 ms). This is a good trap.
- They will also struggle with writing both MRAM copies with the same generation before telemetry leaves, and with tuning planner reserve/hysteresis against the 44% vs 30% bounds.
- Hints 6 (two copies), 8 (seq across cut) and 11 would help weaker students; strong ones need none.
BLOCK DONE