# Journal of Radu Constantinescu

## Block 1 (~min 0)
Review session for adoption. Read problem.md, renode/README.md, firmware header/main/starter and the sample test suite. Contract is clear; sample suite is substantial (1000 lines) and graded suite has 139 checks. Starting with the untouched starter as a student would: running the twin once.
Expect: build succeeds, validation fails with SipHash/wire/journal failures; report should tell a student little because stub returns 0/-1.
Result: 1/10 points; protocol suite 42/113 in SipHash/wire area (tamper-reject checks pass trivially against all-zero EID), all journal/endurance areas 0, all tags fatal on state_boot. Student-facing report is clear about failing areas.
Next: implement TODOs 1-6 (SipHash, ratchet, packet, verify, journal boot/reserve, next_payload) then run check.
Implemented all six TODOs. Had to compact formatting to fit block typing allowance (207/240 lines). Running native `check` now.
Expect: all sample areas pass or reveal a journal subtlety.
Result: compile error -Werror=maybe-uninitialized on best_key; initialized it. check passed all 70/70 + 11/11 + 8/8 + 5/5 + 5/5 + 6/6 + 4/4, failures=0.
Feeling: confidence 4/5. Sample suite is strong and honest, but graded suite has 139 checks and more corruption fixtures.
Next: run the twin to see fleet behavior and report.
Result: full twin 10/10, all fleet checks pass, recovered epoch=48, energy 35/80. Core task solved in one block.
Feeling: confidence 5/5 on correctness; the lab works and the specification is precise. Concern as instructor: a strong student can do it in ~70-90 min of a 2-hour slot, median student likely 2.5-3x => may need 2 slots.
BLOCK DONE

