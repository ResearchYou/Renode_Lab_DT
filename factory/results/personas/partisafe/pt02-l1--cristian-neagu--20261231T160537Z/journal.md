# Journal of Cristian Neagu

## Block 1, start (~min 0)
Sat down, skimmed problem.md and the starter. Six pure functions are placeholders, supervisor is a stub. Pattern is obvious: fill the pure functions first (bits/bytes stuff I know from Go), then wire up the Zephyr user thread and memory domain. Not going to reread the whole statement; will run the twin and fix the first red check.

Doing: implementing ps_pure.c (size round-up to power of two min 32, legality, overlap, classify, wait 0..100 ms).
Expect: host-tests green, build green.

## Block 1, run 1 (~min 36)
Result: build failed on static assert in K_MEM_PARTITION_DEFINE for scratch/stack (start not a compile-time constant because ps_scratch is a linker symbol). Also FLASH_BASE name collided with the STM32 header.
Feeling: annoyance 3/5, confidence 4/5. Quick fix: plain k_mem_partition structs and assign .start at runtime.

## Block 1, run 2 (~min 39)
Result: build passed, host tests 103/103, all twin checks green, 25/25 points. Grader gave PS_SEED etc. Done in two runs. Feeling: good, leaderboard points secured; the pure-functions comment about "one step short" never bit me because I wrote the sizing from the table directly.
BLOCK DONE