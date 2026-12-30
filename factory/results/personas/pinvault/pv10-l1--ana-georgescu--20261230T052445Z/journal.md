# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md, renode/README.md and all given sources. Straightforward. Design notes:
- pin_equal: XOR/OR all six digits, no early exit (constant instructions).
- policy: wrong counter; >=5 starts 30 s lockout; boot with wrong>=5 starts full 30 s; right resets counter.
- lock: journal record BEFORE HUB_RESULT so a cut at the instant of the answer keeps the wrong count; read digits/PIN before any branch for constant instruction count; bolt opens 5 s, timer resets on repeated OPEN, closed at boot.
Realism note: hub store write is not realistic flash (no flash controller in emulator), fine for a lab.
Next: run check.
Result: check passed all samples (57 typed lines, stays in 20 min block).
Next: run-twin to see grader checks.
Feeling: confidence 4/5, frustration 1/5.
## Block 1, run 1 (~min 20)
Ran the twin: all 9 checks, 17/17 points, first try. Slowest answer 0.03 ms, bolt closed 5.000 s after last OPEN, constant-time difference 0.00 instructions.
Mentor notes:
- The task is well specified; a Zephyr dev can do it in one pass. My main care points were: journal write BEFORE HUB_RESULT (cut at the instant of the answer), boot with wrong>=5 starts a full 30 s lock-out, and branchless pin_equal with no early exit and digits/PIN read before any branch.
- Realism caveats for students: HUB_PIN is a plain register read returning the secret PIN in the clear — fine for the lab, but a real product would not expose PINs to firmware like this; the hub store with bit-clearing words emulates flash but there is no flash controller/wear model, so "store full after 1024 records" is the only wear concern. The 500 ms "ready after power on" wording is slightly ambiguous (grader waits, firmware does not need a delay).
- Host tests cover pin_equal/policy well (101 cases), though sample tests alone only check a few cases.
- What students will struggle with: ordering the journal append before the answer, re-arming the lockout on the 6th wrong after expiry, and keeping the comparison branchless/reading all digits before branching. Hints 2 and 4/7 seem well targeted.
BLOCK DONE

