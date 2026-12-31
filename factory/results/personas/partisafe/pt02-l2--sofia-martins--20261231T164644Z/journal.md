# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and renode/README.md carefully. Notes:
- Abbreviations/jargon used without definition in the statement: "MPU", "MMFAR", "TOCTOU" are in the Terms table, so okay. "kobj" is also in Terms. "STAMP" is defined under "marker". "PEEK" is only shown in an example, not in the Terms table: I had to infer from the log example that PEEK is a read word. "npriv" is only in the R2 line and example, not defined explicitly, I infer it means "not privileged" (user mode). "tid" is the thread id. "quarantine window" defined. "release job" defined.
- Math for ps_after_fault: keep the fault times since release. On the 3rd fault test now - oldest <= 1000 ms => PS_QUARANTINE, else a wait of 40..200 ms. I will use 100 ms. After quarantine the next fault after a release starts clean. Check 0,900,1800,1900: third at 1800 is 1800 ms after 0 so no; fourth at 1900 compares with 900 -> 1000 ms included => quarantine. So I must keep the last two times when the third does not quarantine, not reset.
- Supervisor: release job answers OK and clears faults/quarantine; quarantined jobs get QUAR without starting plugin. Timeout 70 ms is inside 50..100. A timeout counts as a fault for quarantine; a rejected result does not. For toctou I will let the thread run 1 ms after the signal, abort, and check the single value read; 1800 then becomes REJECT, which the statement says is accepted.
Plan: edit ps_pure.c first, run `check` (host tests), then supervisor.c and `run-twin`.

## Block 1, check 1 (~min 5)
Doing: implemented ps_after_fault with a 3-entry history (shift on overflow), 100 ms wait, quarantine when new-oldest <= 1000 ms; ps_release clears n. Changed RESTART_MS from 10 to 100 (source: problem.md R9/R14 says 40..200 ms at level 2).
Expect: all host tests green.
Result: 37/37 passed. The quota/difference arithmetic works on the example 0,900,1800,1900 too.
Feeling: confidence 4/5, frustration 1/5. The statement is quite dense but the Terms table helped.

## Block 1, run 1 (~min 28)
Doing: added quarantined flag, release job handling (OK, clear health), QUAR answer for jobs while quarantined, 70 ms semaphore timeout answered TIMEOUT and counted as a fault for quarantine, back-off sleep only when not quarantined (source: problem.md R15 and "After the fault or timeout that starts the quarantine, either waiting out the back-off or not is accepted"), reject cmd outside 0..1000 without touching valve or health. Added k_msleep(1) after the signal so a toctou plugin writes 1800 before abort, then abort before reading cmd (source: problem.md R12/free design choices).
Expect: build and host-tests pass, deadline/range/copy/object/quarantine pass, maybe all 39.
Result: passed 39/39, 18/18 checks, verdict pass. Run took 28.7 min of session time because I typed 43 lines this block (over the 30-line pace), but still within my 60-line allowance.
Feeling: confidence 5/5, very relieved it passed first time; slight worry about the wording of "toctou" but the check copy passed.
Next: session goal reached; write feedback if the harness asks.

