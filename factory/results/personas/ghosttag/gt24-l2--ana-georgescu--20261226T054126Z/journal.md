# Journal — Ana Georgescu

## Block 1, before run 1 (~min 4)
Read the problem statement once and the starter. Level 3: SipHash, ratchet, packet build/verify are given; TODOs 5 and 6 (journal boot/next_payload) are mine.
Doing: implemented two-page journal scan, torn/uncertain detection (skip 32 epochs), lease reservation (write body then commit, rollover erases the other page), and next_payload ordering (renew at lease_end before emit, ratchet after increment). Stored journal_next as next slot offset; slot >= 102 triggers rollover.
Expect: native suite passes; twin may expose a subtle recovery/ordering issue.
Notes on realism: flash here is byte-writable 1->0 with instant sys_write8, no write time/alignment; a real nRF52840 NVMC word-granular write and flash page erase latency would make this far more delicate. Also two pages without a swap/erase-safe header is unusual for Zephyr; normally use littlefs/NVS with wear levelling.

## Block 1, after run 1 (~min 40)
Result: all sample/graded protocol checks passed (exit=0, 139 checks across SipHash/wire, normal recovery, torn writes, corrupted record, page rollover, endurance). Twin reached 8 s: GHOST_VALIDATION passed=1, 11/11 checks, energy 75/80, power-cut recovery correct (newest record page 0 slot 101 resume 1696 + torn page 1 slot 0 -> boot 2 at 1728, new record page 1 slot 0 resume 1744 erase_count 1). One run only.
Feeling: confidence 5/5, frustration 1/5. The contract was unusually precise; the only friction was the typing-line allowance rejecting the first two run-twin attempts (started at 174 lines, trimmed to 160), which cost 40 session minutes for one edit.
Mentor notes: students will mostly trip on (1) the uncertain-slot window and the special "newest in slot 101 -> check other page slot 0" rule; (2) writing the commit as a separate 4-byte write; (3) not rewriting torn slots; (4) reserve-before-emit ordering so a power cut wastes leases but never repeats an epoch. Realism issues: simulated flash has no NVIC write time or word alignment, erase is instantaneous, and sys_read8 per byte is a Renode abstraction. The 16-line typing/noisy-count budget was unexpected. Task solved.