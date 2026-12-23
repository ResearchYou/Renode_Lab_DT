# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter main.c first. Bare-metal STM32F4 registers, no HAL, no Zephyr — fine, at least I know this. Flash driver and record helpers are already written; only two stubs left, `persist_state` and `restore_state`. Comments in the file spell out almost exactly what to do. Skimmed problem.md too: flash sector 1 holds snapshots, newest = highest counter, compact at boot. Same pattern as storing calibration/NVM records with a sequence number in automotive ECUs, except there I use the vendor flash stack.
Plan: write both functions now, build and run once. Naming and error prints in the same UART style as the rest.

## Block 1, run 1 (~min 8)
Doing: implemented `persist_state` (record_from_state, first blank slot via record_is_blank/record_write, erase sector 1 + slot 0 when full) and `restore_state` (scan all slots with record_valid, keep highest counter, record_to_state, erase + compact to slot 0, else erase only, print restored counter).
Expect: boot line "restored counter=4", persistence checks green.
Result: 28/28 PASS on the first run. Boot shows "restored counter=4", harness lines appear after request 6 and resume at 7; all replay, precedence and power-cut checks green. The flood of `Unhandled write ... PSIZE` warnings from the Renode flash model is noisy but harmless, as the problem notes said.
Feeling: confidence 5/5, frustration 1/5. That was almost too easy — the starter gave away the whole design; real NVM code needs erase/program retry and power-fail atomicity, and erasing on every AUTH would wear the sector out fast in production. But it passes for the lab.
Next: none needed, done in one run.
BLOCK DONE