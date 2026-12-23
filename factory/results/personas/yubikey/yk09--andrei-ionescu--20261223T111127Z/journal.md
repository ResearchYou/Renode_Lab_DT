# Journal of Andrei Ionescu

## Block 1, run 1 (~min 8)
Doing: skimmed starter first (level 3 persistence, flash driver and record helpers already written), then read problem.md "Level 3: survive a power cut" and "Replay rules". Implemented persist_state (build record, find first blank slot, erase sector1 if full, write) and restore_state (scan for highest-counter valid record, load it, print counter, erase and compact to slot 0). Straightforward flash wear-leveling by appending slots; no HAL here, just register macros, fine.
Expect: firmware builds, all 24 checks pass, counter continues at 4 after the power cut at request 6.
Result: built clean (3840 B text), 28/28 checks PASS on first run. UART shows restored counter=4 after reset, slot writes 0..11 appending as intended, compaction not exercised by this short run but logic is there. No hints needed.
Feeling: confidence 5/5, satisfaction high. Flash driver API was given, so this was easier than expected — no CubeMX/HAL wrestling, though a real product would wear-level better than erase-per-full and the boot erase+recompact is a power-loss window to think about.
Next: done. Could mention in feedback that the record helpers leave only the decision logic; toolchain naming differs from STM32 HAL but that is fine for a lab.

BLOCK DONE