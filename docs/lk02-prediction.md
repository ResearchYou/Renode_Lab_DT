# lk02 prediction (MeterLink build step 1, first half), written before any pod

Written 29 Dec 2026 23:12 local, before the first pod. Nothing of MeterLink has flown.

## First risk: failed checks expected on the twin, per variant and seed

The twin is the smoke firmware (harness `firmware/` + `trusted/smoke/smoke/`) against
`ReaderPeer.cs` on the same plan. The right-hand values are `link.py`'s own flight of the same
variant: `reference` for the plain smoke, the named mutant for each switch. Prediction: the
twin's failed-check set equals the model's on every seed.

| Variant | Level | Twin seed 1 | s2 | s3 | s4 | s5 | Model (`link.py`) |
|---|---:|---|---|---|---|---|---|
| plain | 1 | none | none | none | none | none | none on every seed |
| plain | 2 | none | none | none | none | none | none on every seed |
| `stop_and_wait` | 2 | `window-used` | same | same | same | same | `window-used` |
| `rnr_as_rr` | 2 | `not-ready` | same | same | same | same | `not-ready` |
| `resend_oldest` | 2 | `retransmit` | same | same | same | same | `retransmit` |
| `t1_50ms` | 2 | `retransmit` | same | same | same | same | `retransmit` |
| `idle_from_connect` | 2 | `reads split ignores long window-used once idle-end` | same | same | same | same | the same seven |

No check outside the lists of SPEC section 6 is expected. The five switches fail their named
check on every seed; `idle_from_connect` also fails the six other checks the model's seeds 1..5
fail (`not-ready` is not among them on these seeds).

Expected frame-sequence differences between twin and model, if any, only from the clock: the
model's timers land on its 500 us grid with the plan's `phase` (up to 0.5 ms early) and it
reacts in 16 us; the firmware's relative waits are up to 0.5 ms late and it reacts at the
interrupt. Check sets are predicted equal.

## Calibration (known answer, before any flown log is judged)

`judge.py` on `link.py`'s own log for `reference` on seed 1 must pass every check at level 1
and at level 2; on `link.py`'s log for `silent` it must fail every check except
`run-completes` at both levels.

## Other expected outcomes

- Same seed twice in one pod: the two `reader.log` files are byte-identical (`cmp` equal).
- A log cut before its `END` line is void, not FAIL.
- Plain smoke wall/processor/peak memory per level: first measurement in this task.