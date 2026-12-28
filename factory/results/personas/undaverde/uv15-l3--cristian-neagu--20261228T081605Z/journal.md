# Journal of Cristian Neagu

## Block 1, start (~min 0)
Doing: read problem.md once, skimmed starter. Wrote plan_decode from section 3 (source: problem.md "The new pure function") and wired PLAN/PREEMPT/RELEASE handling into control.c: pending plan adopted at cycle boundary via WAIT_ALIGN, preempt waits for min green / ped, holds PH_PREEMPT_G, release goes yellow/all-red and realigns.
Expect: host tests green; twin maybe some check red first time.
Feeling: confidence 3/5, tired 3/5. 2 a.m., want green checks fast.
Next: check.
Result: check: 10 cases, 0 failed. Good.
Next: run-twin, see first red check.

## Block 1, run 1 (~min 31)
Result: 39/39 passed on first twin run! plan-change and preemption both green. Build + 85 pure tests green too.
Feeling: confidence 5/5, happy/tired 2/5. Nice, done before pizza gets cold.
Next: write feedback and stop.

BLOCK DONE

