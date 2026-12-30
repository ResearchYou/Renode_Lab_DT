# Journal of Andrei Ionescu

## Block 1, run 1 (~min 14)
Doing: read all src/ first, then skimmed problem.md. Filled in BMCA comparison/table with 1.8 s timeout (Announce is 0.5 s, one lost is fine), median-5 filter with asymmetry subtracted (source: problem.md section 8 sign formula), servo_hold returns integral term, quality_lost returns HOLDOVER if locked.
Expect: sample tests go green, then twin shows if the median lag makes the PI swing.
Feeling: confidence 4/5, frustration 2/5. Weird that there is no Makefile/west, just commands on PATH; fine.
Next: check.

## Block 1, run 2 (~min 26)
Doing: ran twin with the same code. Host suite 115/115, all 15 checks passed, 31/31 points. Max error while LOCKED 0.363 us, holdover error 0.306 us, acquire 6.41 s. Median-5 lag did not make the existing PI swing, so left gains alone.
Result: pass, verdict=pass. Done before the block really got going.
Feeling: confidence 5/5, satisfaction 5/5. The HW abstraction is clean; too bad about no west/devicetree to actually learn Zephyr, this is basically bare-metal C with printk.
Next: fill feedback.

BLOCK DONE

