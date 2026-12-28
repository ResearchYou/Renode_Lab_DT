# Journal

## Block 1, start (~min 0)
Read the starter C files first, then skimmed problem.md (this Zephyr/Renode setup is not CubeIDE; whatever, the modules are plain C). Filled in the three TODO modules in one go: twohand state machine with 500 ms window + release latch, valvemon switch/command 30 ms discrepancy, crossmon XSTATE build/rx/compare with 20 ms timers. Typed all three before first run, like usual.
Expect: sample suite should mostly pass; maybe some edge cases in twohand.
Result: check passed 24/24, SUMMARY pass=24 fail=0. Wrote all three modules in one big chunk, 126 typed lines, so this block cost 36 minutes. Compiler flags -Wall -Wextra -Werror clean.
Feeling: confidence 4/5, annoyance 2/5 at the native test harness / Zephyr quirks, but C modules behave like normal C.
Next: full twin run to see the 17 graded checks; expect possible corner cases in crossmon/twohand under injected faults.

## Block 2, run 1 (~min 36)
Doing: running run-twin on all three modules as written; sample suite already green 24/24.
Expect: most functional checks pass; maybe edge faults around timing.
Result: run-twin passed 17/17 checks, 100/100, LAB_RESULT verdict=pass on first full run. All three modules held up under P/N/E faults; crosslink rejection, valve monitor, comm class and curtain share all green. Took ~351 s wall (Renode), seed 329124308. Sample gate passed=31 failed=0.
Feeling: confidence 5/5. Honestly not bad for a Zephyr-free plain-C module set; the .c modules are the easy part, the Zephyr/Renode tooling is what I would complain about.
Next: nothing left; all checks pass.

BLOCK DONE