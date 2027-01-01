# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once completely. Table is clear: 8 routes, sections mask per route, two point machines, six signals. Pure functions are trivial table lookups.

Implementing all four pure functions with a route_sections[9] table, and a full raillock.c state machine: per-route held/passed/destination-seen, per-point drive owner with 6.05 s first-detection timeout, panel mask recomputed from held routes, signals from rl_aspect and red after first-section occupancy. Scan every 10 ms with k_msleep.

Expect: host tests green, and probably most of the twin checks on the first run. Things I want to watch in rail.log: timeout timing (6.0-6.1 s), release edge vs TRAIN leave on destination, and whether re-driving after a later detection loss is needed.

Block 1, check 1: compacted both files to fit the block's typing allowance (106 typed lines, still over the 80-line pace so the block costs 26.5 min). check: 24 passed, 0 failed on the sample pure suite.
Next: run the twin to see the full 24-point run.
Block 1, run 1 (~min 27)
Doing: run-twin on the full implementation.
Expect: pure host tests green; lock/answers/points/aspect/grant/release likely green. Unsure about timeout edge, detection-loss cases and any subtle release timing.
Result: 24/24, 11/11 checks green on the first twin run (seed 1043078283).
- Pure host suite: 1377/1377.
- Fault case n=8 route 4: drive on 34.975160, ANS failed 41.033598 = 6.0584 s, drive off and LOCKS cleared in the same scan (2 ms later). In range 6.0-6.1 s.
- Drives stop 2-3 ms after DET arrives; signals follow 1-3 ms after proof. Signal drops 2 ms after first-section occupancy.
- Release clears the held route's bits about 10 ms after the destination's TRAIN leave. E.g. route 8 released together at 16.190848 leaving mask 6; route 1 released at 23.908271 leaving mask 48. Good.
- CPU ~32.8 s, busy 0.002; 10 ms k_msleep scan is fine.
Mentor notes for the hackathon:
- The statement is long but complete; the pure functions are a 20-minute warm-up and the real work is the route state machine. Students will mostly trip over: (a) releasing when the sections are merely free instead of tracking destination occupied-then-left; (b) keeping the green after the train passes the signal; (c) the 6 s timeout counting only until first detection, not on later loss; (d) refusing while its point is driven or route already held; (e) treating the destination as the second section, including routes 5/6 (AW) and 7/8 (AE). Hints 3-8 map directly to these.
- Realism: the twin is a clean discrete-event abstraction. Things real hardware would show that it does not: point machine current/obstruction and detection bounce (detection switches 0,0 then 1 in one sample; no contact chatter at 10 ms), a fault (PFAULT) simply forces both detection bits 0 for 6.5 s with no drive current feedback and the machine magically stays where it was, and a broken track circuit is indistinguishable from an occupied section. Signal lamps have no proving/field check beyond the pin.
- Also on real hardware you would not poll the model registers every 10 ms and the desk answer latency would be dominated by the poll period; here ANS is 0.1-5.1 ms because the model presents the request right before our scan.
- The 80-line/block typing metric punishes writing the whole interlocking at once; a realistic expert types ~200+ lines of C for this, so the first block ran over pace (106 lines, 26.5 min). Not a bug, but worth noting in calibration.
Feeling: confidence 5/5; the scenario is fair and self-consistent. No hints needed.
BLOCK DONE