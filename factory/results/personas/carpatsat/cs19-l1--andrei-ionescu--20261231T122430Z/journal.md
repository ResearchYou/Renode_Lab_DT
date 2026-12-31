# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter files first. main.c is a 50 ms loop calling ccsds/telecommand/modes/housekeeping; four files are empty stubs. Skimmed problem.md: CCSDS packets, HMAC-authenticated telecommands, mode machine, HK packet. Feels like STM32 HAL project without the HAL - at least no CubeMX. I'll write all four modules in one go and run the twin.
Feeling: confidence 4/5, frustration 2/5 (Zephyr/host test setup is unfamiliar).
Next: fill ccsds.c, telecommand.c, modes.c, housekeeping.c.

## Block 1, run 1 (~min 34)
Doing: wrote all four modules in one pass (ccsds build/parse, tc_check with length/APID/MAC/counter/opcode/state order, mode machine with debounce, HK pack). Typed 119 lines, block costs 34 min.
Expect: build + native-tests green on first try; bench maybe some HK timing surprise.
Feeling: confidence 4/5, frustration 2/5 - wrote it like the STM32/FreeRTOS stuff at work, just without HAL. Annoyed that typing 119 lines burns 34 minutes instead of 20.
Next: run-twin.

## Block 1, run 1 result (~min 36)
Result: everything green on the first shot - 66/66 host cases, 11/11 bench checks, 24/24 points. Run took ~120 s wall on the emulator.
Feeling: confidence 5/5, very satisfied; a bit surprised there was no Zephyr devicetree/Kconfig fight at all since I only touched the pure C modules.
Next: session passed, write feedback.

BLOCK DONE