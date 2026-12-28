# Journal of Cristian Neagu

## Block 1 (~min 0)
Did: read the spec and the pure starter, wrote all the pure functions (CRC-32 via crc32_ieee, record build/validate, newest/next_slot using valid slots and lowest seq, boot frame with my own CRC-8). Ran `check`: 22/22 pass.
Feeling: confidence 4/5, annoyance 2/5 — the typed-line meter ate my block when I tried to write watch.c at the same time; reverted watch.c to fit the allowance.
Next: write watch.c (pump first on fault, record into next slot, boot report, ack marker in store word 64) and run the twin.
BLOCK DONE

## Block 2 (~min 24)
Did: wrote watch.c compactly (boot report, ack marker at store word 64, pump off on unacked boot, pump off first in fatal hook, record write via sw_next_slot). First run failed build: my static crc8 clashed with Zephyr's crc8; renamed to my_crc8. Second run: 24/24 pass, all checks green, seed 1756320575.
Feeling: confidence 5/5, happy — done in one block once the code compiled. Build error was a classic copy/name clash, quick fix.
Next: nothing, passed.
BLOCK DONE

