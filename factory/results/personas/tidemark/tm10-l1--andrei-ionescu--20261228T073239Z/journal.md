# Journal of Andrei Ionescu

## Block 1, before first check (~min 10)
Read the starter files and the register header first, then skimmed problem.md. Wrote all of tm24.c in one go: CRC-16/CCITT-FALSE, 64-bit compensation, reset frame, ID polling, single PROM read, then single-shot OSR 8 every 100 ms with a 7-byte raw read. Used 6 ms sleep instead of 5 for the 4.1 ms conversion, and absolute uptime scheduling so the period does not drift. Feels straightforward, mostly STM32-style register access with SPI frames. Running check to see if the compiler agrees.
Result: check passed first try, all host vectors green including the 64-bit overflow sample and PROM CRC seeds. Good, the formulas are right.
Next: run the full twin (run 1) to see the chip timing checks. Expect build/host/values fine, uncertain about line timing and reset quiet time.

## Block 1, run 1 (~min 11)
Doing: running the twin on the full driver.
Expect: pure function checks green; line-values should pass if the latched raw pair matches. Might trip reset-timing or line-period if my 5 ms wait/absolute schedule is off.
Result: 18/18, all 12 checks pass on the first twin run. Seed 1132301365. Worst T error 503 us, worst period deviation 1001 us, 100 lines. No busy reads, protocol clean. Honestly the emulator was fast and the datasheet was explicit; the invented part behaved like a sound SPI peripheral.
Feeling: confidence 5/5, satisfaction 4/5. Got it done in one run.
Next: write feedback. Not much to complain about except the task was maybe too easy for someone with STM32 SPI experience; Zephyr barely showed up because main.c hides it.

BLOCK DONE

