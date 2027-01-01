# Journal of Cristian Neagu

## Block 1 (~min 0-6)
Read problem.md once, skimmed control.c stub and test_sample.c. Writing the whole cascade from scratch: modes, outer P on altitude, inner P+I on vz, throttle clamp and ramp.
Expect: compile, maybe some tuning on gains. Feeling: 3/5 confidence, 2/5 patience (2am, want green checks).
Result: check passed 16/16 on first try. Annoyed that typing 97 lines charged 38.8 min for the block — the line counter is harsh.
Next: run the twin to see the flight checks.
## Block 1, run 1 (~min 12)
Result: twin ran, build okay, but graded host suite 49/50: largest sink speed 1.231 m/s vs 1.2 limit. Real speed overshoots command; I commanded 1.0 and got 1.23.
Change: drop VZ_SINK_MAX to 0.85 (source: run report).
Expect: sink held under 1.2, now the 13 flight checks run.
Result: 16/16 checks, 30/30 points, both flights pass. Landing at 55.2 s and 46.5 s, quiet throttle ~0.84/0.86.
Feeling: confidence 5/5, satisfaction 5/5. Whole thing solved in two runs once the sink limit had margin. Harsh part was the 97-line block charge costing 38.8 min just for writing the controller in one go.
Next: done, session passed.

BLOCK DONE

