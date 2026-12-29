# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read all the starter files before the problem statement like usual. Level 3 leaves inputs.c and pg_scan() in scan.c open; stroke.c, supervision.c, valvemon.c, crossmon.c and twohand.c are already done. Zephyr project, but the core is plain C modules with a native test Makefile, so I can iterate with `check`. Wrote both TODO modules in one go: inputs.c with equivalent/antivalent pair checking, 50 ms discrepancy timers, open-then-closed latching and reset falling-edge clearing; scan.c wiring watchdog, inputs, twohand, reset edge fanout, valve monitor (armed on first closed spool/down command, using previous scan's valve command), stroke and crossmon, blocking twohand starts while partner state is LOCKOUT/SAFE. Expect compiler errors or a few failing sample checks first. Feeling: confident 4/5, a bit annoyed the tooling is not CubeIDE. Next: `check` to compile and see sample results.
Result: check compiled clean with -Werror and all 24 sample checks PASS (SUMMARY pass=24 fail=0). Not shocked, the modules are small; the hidden suite may be pickier on reset-edge details. Next: run the full twin to see the 17 graded checks.
Result: run-twin first try passed all 17 checks, 100/100 points, host suite 167/167, seed 591579248. No hints used, one run used. Native suite matched the emulated board, plant reached BDC with dwell 210-230 ms, curtain stop margin 36 ms, controller share 7 ms. Honestly satisfying for a Zephyr/Renode stack I had never touched; the native Makefile is a nice feedback loop, though the 5+ minute Renode wait is painful compared to a debugger. Would have liked STM32-style register names and CubeMX, but the C modules are clean.
Feeling: confidence 5/5, annoyance 2/5 at the slow twin and opaque Zephyr setup.
Next: done, session passed.
BLOCK DONE

