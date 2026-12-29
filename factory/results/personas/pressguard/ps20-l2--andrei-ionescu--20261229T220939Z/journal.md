# Journal of Andrei Ionescu

## Block 1 (~min 0-32)
Skimmed the starter and headers first, then the spec. Wrote the whole codec (CRC-32 with the conn id folded in LE, INPUT/OUTPUT/XSTATE pack/unpack, pg_classify) and supervision (error counters, passivation, 30 ms watchdog, reset-edge reintegration) in one go, like I would on STM32.
Ran `check`: compile clean with -Werror and 24/24 sample tests PASS.
Feeling: confidence 4/5, mildly annoyed that `pg_sup_ok` vs `passivated` semantics had to be guessed from header wording. Also 112 typed lines cost me 32 min — too much typing at once.
Next: run the twin to see the real graded checks.
BLOCK DONE

## Block 2, run 1 (~min 32)
Doing: running the twin on the code that passed the sample suite.
Expect: boot-ready and production should pass; network fault checks may expose supervision edge cases.
Feeling: confidence 4/5, curious how the emulated timing looks.
Result: 17/17 checks PASS, 100/100 points, first twin run. All network classes, watchdog, reset-edge reintegration and crosslink checks green; host suite 167/167. Nothing to change.
Feeling: satisfied, 5/5. The initial two-module implementation was correct on the first full run. Still annoying that the whole thing builds on a Zephyr/Renode setup so far from Keil; the module split is clean though.
Next: write feedback.
BLOCK DONE

