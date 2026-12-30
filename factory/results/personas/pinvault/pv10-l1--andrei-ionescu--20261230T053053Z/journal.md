# Journal of Andrei Ionescu

## Block 1, start (~min 5)
Read the starter first (obviously), then skimmed problem.md. Not Zephyr like CubeMX, just plain C with a hub register block; no HAL, fine. Wrote all three files in one go: constant-time XOR accumulate in pin_equal, wrong counter + 30 s locked_until in policy, and lock.c with journal-before-answer so a battery pull at the answer keeps the count, plus bolt timer at now+5000 ms and reboot lock-out when wrong >= 5. Expect native samples to pass first try. Feeling: confidence 4/5, mild irritation at no real toolchain visibility.
Next: check.
Result: check passed all samples on the first try. Native tests are trivial, the real risk is the hub timing/battery logic.
Next: run-twin to see the full grader checks.
Result: 17/17, 9/9 checks green on the first twin run. 218 entries correct, bolt 5.000 s, lockout and battery-pull green, constant-time difference 0.00 instructions. Fastest possible outcome; honest code, no tricks.
Feeling: confidence 5/5, pleased. Still think the Zephyr setup is opaque compared to CubeMX, but the task itself is clean embedded C.
Next: session passed, write feedback.

BLOCK DONE