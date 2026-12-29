# Journal of Andrei Ionescu

## Block 1 (~min 0-33)
Read the starter files first, then skimmed problem.md. Straightforward: Hall commutate table, rpm from 12 edges/rev, PI with integral, plus the two L2 helpers in case tests include them. Wrote both files in one go (source: problem.md "What you write" and worked examples). Wasted typing budget: 114 lines put the block at 32.6 min. Ran native `check`, 16/16 host tests pass. Next: `run-twin` to see the plant.

## Block 1, run 1 (~min 33)
Result: 14/16, only overshoot fails 31.44% (raised command). Speed-band, commutation, stop, idle all pass. Read motor.log: acceleration is fast, integral winds up to ~800 permille against a steady need of ~365 (load10) or ~645 (load29). My PI gains were badly tuned: Ki too high, nothing to brake before target.
Changed: added feedforward 0.125*target, Kp=0.4, Ki=1/1000; freeze integral when |err|>600 rpm or saturated high; clamp integ; use Hall period only for rpm (the `since` estimate made 1 ms speed noisy).
Expect: overshoot under 8%, speed band still holds.
Feeling: confidence 4/5, slightly annoyed at wasting a run on tuning.
Next: run-twin.

## Block 1, run 2 (~min 40)
Result: 16/16 on seed 566802494, all checks pass including overshoot. Host tests 16/16. Build, trusted inputs, run-completes, idle all good.
Feeling: confidence 5/5, relieved. Different seed than run 1, so the gain change is not the only difference, but the overshoot margin should be much larger now with feedforward plus limited integral. Note to self: Zephyr API is fine, but renode and the devicetree stuff never came up because the harness hides them. Would have preferred a direct seed replay flag to test margins.
Next: session passed; write feedback if asked.

BLOCK DONE

