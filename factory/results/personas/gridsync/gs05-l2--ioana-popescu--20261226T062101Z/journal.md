# Journal of Ioana Popescu

## Block 1, before run 1 (~min 15)
Read the problem once top to bottom. I did not know what BMCA meant; section 3 explains it is just comparing Announce fields in order. Started where section 7 says: `bmca_compare`, `masters_announce`, `masters_best`. I copied the style of the given structs and made a table of 16 slots in `state.h`. Chose a 2.0 s timeout for a master that stopped announcing (one lost Announce is 1.0 s gap, and HOLDOVER must be by 2.5 s).
Expect: maybe the build works and some level 1 checks pass, but asymmetry/filter are still from level 1 so accuracy will be off.
Result: build PASS, trusted-inputs PASS. native-tests FAIL: 88 of 115 cases right, all failures are filter-00..filter-04: "filter_one returned 1, 2633, late messages must not move the offset by more than 300 ns". The simulation checks were not run because the host suite failed.
Feeling: confidence 2/5, frustration 4/5. I typed more than I thought (the compile error about the allowance said 60 lines, then I deleted lines until it let me run, and it still says this block cost 40 minutes, of!). I did not even get to test BMCA in simulation because filter failed first.
Next: fix `filter_offset` (asymmetry and ignoring late messages). Also remember to keep changes smaller per block.

## Block 2, before run 2 (~min 45)
Did: looked at section 2 and `exchange_offset`. The formula `(ms - sm)/2` includes the asymmetry, because `ms` has the master-to-node delay and `sm` subtracts the other delay. Since `asymmetry = (d_m - d_n)/2`, I subtract `asymmetry_ns`: `(ms - sm)/2 - asymmetry`. For waiting: in section 2 only positive waits (20-200 us), and at most 2 of any 8 messages of one direction wait. So I put the last 8 `ms` and `sm` in a ring buffer and use the minimum of each separately. I avoided a median because a late `ms` and a late `sm` in different exchanges give opposite signs.
Expect: asymmetry test gives 1200, late messages no longer move the offset, host tests pass and the simulation finally runs.
Feeling: confidence 3/5, still a bit unsure about the minimum lagging behind the clock, but let's see the report.
Result: build PASS, trusted-inputs PASS. Host tests: 113 of 115 right! Only two failures: `hold-rate: hold returned 0, the learned rate is kept` and `lost-after-lock: lost returned 0, HOLDOVER`. My filter and BMCA passed the host tests. Simulation still not run.

## Block 2, before run 3 (~min 58)
Did: looked at `servo_update`: `integral_ppb` is the part that learns the crystal, while the P term (`- offset * KP`) is the reaction to the last noise. Section 4 says the last rate you set contains your answer to the noise; the crystal error is something else. So `servo_hold` should return `s->integral_ppb`. In `quality.c`, if `q->locked` was true before the master disappeared, the honest answer is `GC_HOLDOVER`, otherwise `GC_UNSYNC`. I removed the `(void)` lines.
Expect: all host tests pass, and now the 85 s simulation will actually run and show me the checks.
Feeling: confidence 3/5, curious and nervous about the simulation.
Result: build PASS, native-tests 115/115 PASS, trusted-inputs PASS. Simulation ran to 85.02 s! Score 21/31, 11/15 checks passing. 4 checks fail:
- acquire: pmu1 LOCKED at 20.93 s (expected by 15 s)
- accuracy quiet: largest error 1.113 us on pmu1 at 16.30 s (15-18 s)
- honest-quality: pmu1 LOCKED only 80.2% of the time with a master (expected 95%)
- recovery: pmu2 still not LOCKED below 1 us after 7.41 s
Passed: thermal, congestion, foreign-messages, no-step, request-rate, best-master, holdover, run-completes.
Hmm, why is the error about 1 us and why does LOCKED drop? The thermal and congestion checks passed, so the filter is not completely broken, but in quiet time 15-18 s something is off by ~1 us. The hint says "A constant error of some us is a term missing from the offset, not a servo problem." Wait, maybe the asymmetry sign is wrong? No, best-master and host test passed, but host test had ms=10700, sm=6300, asym=1000 and expected 1200. My code does (10700-6300)/2 - 1000 = 1200. So sign is right there. Maybe my window minimum has an offset due to noise, or lag? Also acquire at 20.9 s on pmu1 only (other nodes earlier?) and recovery pmu2. Feeling: confidence 2/5, frustration 3/5. Of, so close. Next block: read the report plot or log, and think about the filter window and servo/quality thresholds.
BLOCK DONE

## Block 3, before run 4 (~min 70)
Did: read the serial log in report.html. The offset printed every second jumps around between about -1.9 us and +4.2 us early, and even after 20 s it is still jumping ±1 us (-1246, 1185, 1935...), with the rate swinging between -35 and -64 ppm. That made pmu1 miss GOOD_IN_A_ROW and stay UNSYNC for a long time. My min-of-ms/min-of-sm filter picks a different minimum as the window slides, so it has its own sawtooth noise.
New idea: compute the offset of each exchange `(ms - sm)/2 - asymmetry` into an 8-entry buffer which is also the FILTER_WINDOW used by the test (`filter-00` etc. passed with that). Sort it and average the middle half. A late ms gives a high offset and a late sm a low one, at most two each in eight, so the middle values are clean, and averaging them reduces noise.
Expect: offset much steadier, error below 1 us in quiet part, LOCKED sooner and honest-quality above 95%.
Feeling: confidence 3/5. I hope the 8-sample window delay doesn't make the servo oscillate.
Result: build and host tests still PASS, but now ALL THREE nodes never reported LOCKED! Serial log shows offset swinging ±1-3 us with a ~2 s period, rate swinging -7 to -16 ppm. The trimmed-mean window of 8 is smooth but delays the offset too much, so the servo swings ("it swings since the filter is in" - I saw hint topic 13 on the brief). My earlier min filter was closer (pmu2/pmu3 did lock) but window 8 also delayed.

## Block 3, before run 5 (~min 82)
Did: changed the filter to use min of ms and min of sm over a window of only 3, instead of 8. Why 3? "Of any eight consecutive messages of one direction, at most two wait", so in any 3 consecutive there must be at least one that did not wait. Waits only add delay, so minimum is clean. A 3-sample window has much less lag than 8, and min only changes when a new low sample arrives. I put it back to separate ms/sm minima because the delayed trimmed mean made the servo unstable.
Expect: less swinging, offset shrinks, nodes lock by 15 s, quiet error below 1 us.
Feeling: confidence 2/5, nervous because run 4 broke everything. Maybe I should also lower the servo gains if it still swings.
Result: WOW, PASS! 31 of 31 points, 15/15 checks, task 13/13. Every node LOCKED by 6.01 s (pmu3). Quiet error max 0.053 us, thermal 0.164 us, congestion 0.131 us, holdover 0.389 us, recovery 0.31 s, rate error max 0.64 ppm, 5-8 requests per second, best master followed with max error 0.100 us. The short 3-sample min window fixed the swing completely.
Feeling: confidence 5/5, very relieved and happy. The key was the "at most two of eight" rule meaning any 3 has a clean sample; the 8-window was too slow for the servo.
BLOCK DONE

