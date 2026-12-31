# Journal of Ana Georgescu

## Block 1, before run 1 (~min 8)
Doing: read problem.md fully once; inspected starter. It erases sector 1 in restore and writes newest back into slot 0, which temporarily destroys the only copy, and persist only ever uses sector 1. Replaced with a two-sector append log: records go into the next blank slot in the newest record's sector; when that sector is full, erase the other sector and start at its slot 0. restore_state scans both sectors, loads the highest-counter valid record, finds the first blank slot after it (skipping torn slots), and sets next_slot/next_needs_erase without writing anything (except first-boot erase of sector 1 when no record exists).
Expect: if my reasoning holds, cuts inside writes leave the previous record intact in the other slot; cuts inside erase happen only when the full/current sector still holds the newest record. All 16 checks green.
Feeling: confidence 4/5, curiosity about the simulator's erase/wear rule.
Result: run 1 (seed 3164327503) passed all 16/16 checks on the first try, 7.0 s Renode wall time, well within the 2.5 s simulated budget. "FLASH WRITE FAILED" lines are just the torn writes reporting -1 before reset, expected.
Next: done. Mentor notes for the lab: the exercise is clean and realistic in its NOR-flash failure model (torn word, partial-sector erase, 0x00000000 virgin sector instead of 0xFF is the one non-real detail, but it is explicitly documented). The hard part for students will be the first-boot 0x00000000 sector and the rule that restore_state must not erase/rewrite the only valid record. Also the wear rule wording ("full or when the other one is") needs careful reading. The "FLASH WRITE FAILED" UART message on a torn write may mislead learners into chasing a non-bug.

BLOCK DONE

