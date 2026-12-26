# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the problem statement once. I understand the protocol part a bit, but the flash power-cut part is new and scary: "two sectors, one of them safe", torn records, erase interrupted. I see persist_state only uses sector 1 and erases it when full; restore_state also erases sector 1 and rewrites the newest record into slot 0. That looks like the dangerous spot: if power fails right after the erase, no record is left. First I will run the untouched firmware to see the 13/16 baseline.

## Block 1, run 1 (~min 4)
Result of untouched run: 13/16, as the statement said. Failing: CUT_TWICE, CUT_IN_ERASE, ALWAYS_A_COPY. The report says sector 1 was erased while it held the only record with counter 13. That matches what I saw: persist erases sector 1 then writes slot 0, and restore erases sector 1 right at boot before rewriting.

## Block 1, run 2 (~min 8)
Doing: I changed persist_state to remember which sector is active and write the next slot there; when that sector is full I erase the OTHER sector and switch to it. restore_state now scans all 106 slots for the newest valid record, uses its sector as active, finds the first blank slot there, and stops rewriting/erasing at boot. Only if no valid record exists (first boot, all zeros) it erases both sectors and starts at sector 1 slot 0. (source: problem.md "What a power cut leaves in the flash", "Rules for the flash")
Expect: the newest valid record stays in the old sector during an erase or torn write, so all CUT checks and ALWAYS_A_COPY go green.
Feeling: confidence 2/5, nervous about FLASH_WEAR and first boot.

## Block 1, after run 2 (~min 28)
Result: 16/16 PASS! All three failing checks are green, none of the 13 broke. FLASH_PROGRAM and FLASH_WEAR also pass. I was honestly surprised it worked first try; I kept checking the log that the counter never dropped to 1 again after a power cut. The answer said session last answer 165.3 ms, under 2.5 s.
Feeling: confidence 4/5, relief. I understand now why keeping the old sector intact until the new record is complete is the key.
Next: done. Maybe read the discussion questions for the exam: each write can tear but old record survives; the check word is programmed last so a torn record never has valid magic+check; erase wear is about 53 AUTHs per sector erase.
BLOCK DONE