# Journal of Radu Constantinescu

## Block 1, start (~min 0)
Instructor-review mode. Read problem.md, the header, main.c, the sample tests, and the renode/ README/files. First run on the untouched starter to see what a student sees in the report.
Result: 1/10 points; starter stubs fail all functional areas, 0/6 tags discoverable, no energy line. Report is readable and honest.
Implemented all six TODOs in one pass (SipHash, ratchet, packet, verify, journal boot/reserve/rollover). `check`: 43/43 sample checks pass. Note: I implemented more than 120 lines in this block, so this block is realistically ~90-100 minutes by the pace rule.
Next: run the twin on the solved firmware, then try lazy-student grader shortcuts.
Run 2 result: host suite passes, but Errata: all tags hit MPU fault "Instruction Access Violation" right after first advertisement (pc 0xffffffff). Diagnostic from reading output/tag-sample.log: I put a 4096-byte `page_bytes` array on the stack in ghost_state_boot; Zephyr main stack is much smaller. Replaced with a 40-byte slot buffer and re-ran check (all pass).
Run 3: retry twin.
Run 3 result: 10/10, GHOST_VALIDATION passed=1, energy 35/80, all 6 tags rotate, rogue/replay rejected, recovered epoch 16. Stack fix worked.
LAZY-STUDENT TRIAL 1 (ATTACK 1): replaced the contract keyed EID with unkeyed `(sector<<32)^epoch`, keeping MAC honest. `check` still passes all 43 sample checks, including "ratcheted EID changes every epoch". Next: twin to see whether grader catches it.
ATTACK 1 result (run 4): caught. Graded suite added two checks not in the sample: "complete 28-byte v3 payload contract vector" (prints expected vs got bytes) and "ephemeral id is bound to device seed". Score 4/10; gateways rejected all tags as untrusted (valid=0, rogues=611 because gateway treated every packet as rogue). Restored the contract EID.
Notes for adoption review: the sample suite lets an unkeyed EID pass completely, so the first feedback a lazy/weak student gets on that misconception is the graded suite (or the twin run). Worth either adding the exact packet vector to the public sample or flagging it in problem.md.
Remaining observation: the sample's 4096-byte stack trap is a genuine embedded-systems lesson (Zephyr main stack is small), but nothing in the lab warns about stack budget; the symptom is an opaque MPU fault pc=0xffffffff. Good authentic debugging, maybe worth a renode/README hint about stack size.
Restored honest firmware. Final check passes 43/43 (check-05). Twin run limit for this block reached (4/4 runs), so the final confirmation twin run moves to the next block; run 3 already showed 10/10 on the identical restored code.

Block 1 wrap-up (instructor review so far):
Strengths: clean 6-TODO decomposition; every check maps to a stated goal; honest sample report; exact 40-byte worked example and torn/corruption fixtures are excellent; hidden suite catches an unkeyed EID.
Problems/risks: sample suite does not include the exact 28-byte packet vector, so unkeyed EID passes `check`; Zephyr main-stack size is an undocumented trap that shows up as an opaque MPU fault before the task's real debugging starts; 8-hour schedule in problem.md is ambitious for a median student (I used ~30-40 min of pure implementation with expert C knowledge, plus ~15 min on the stack fault), and 90 students with PhD TAs will need strong hints around journal recovery and stack size.
Verdict leaning: adopt with changes (add exact packet vector to sample or a hint; document Zephyr main stack size in renode/README; consider trimming corruption/recovery edge cases from the required graded path or allocate more TA support).
BLOCK DONE

