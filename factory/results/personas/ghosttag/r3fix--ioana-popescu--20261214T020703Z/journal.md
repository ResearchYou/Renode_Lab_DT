# Journal

## Block 1, start (~min 0)
Doing: read problem.md top to bottom (as usual) and the starter file.
Notes: 8-hour hackathon compressed into 6 TODOs, only `firmware/ghost_protocol.c` is editable.
Six TODOs: SipHash, ratchet, packet, verify, boot/journal, next_payload. The problem even
gives an expected schedule. SipHash is first and the problem lists the exact input bytes,
so I start there.
Feeling: confidence 2/5, frustration 2/5. Task feels huge. My partner is sick so nobody to
bounce ideas off. "Constant-time MAC compare" and "CRC" will need care.

## Block 1, checks 1-4 (~min 14)
Doing: wrote SipHash-2-4 with the SIPROUND macro and appended the message, then the ratchet from the 0x52/lane input (source: problem.md "Cryptographic contract"). Ran `check`, not the twin.
Result: all 8 SipHash vectors and the epoch-16 vector pass. Wrote TODO 3 and 4 from the contract (company ID, version, EID with 0x45, MAC key XOR and bytes 0..19). All crypto checks green.
Feeling: confidence 4/5. Pleasantly surprised, the vectors were in the sample tests.

## Block 1, checks 5-7 (~min 36)
Doing: wrote CRC32, slot/record helpers, scan, reserve and append with a separate commit write, and boot with the 2-lease bump after an invalid slot (source: problem.md "Persistent journal contract" and worked example).
Result: compiler errors one at a time (forward decl of `journal_append`, unused `next`, uninitialized). After that most journal checks pass, but "RAM advances inside one reserved lease", energy and the 256-epoch write/erase checks fail.
Feeling: confidence 3/5, frustration 3/5. I think the RAM key advances every advertisement instead of once per lease. I changed `next_payload` to ratchet only while inside the lease, but it still fails. Nu inteleg what the test wants exactly.
Next: look again at the lease wording with fresh eyes at the start of the next block.
BLOCK DONE

## Block 2, run 1 (~min 15)
Doing: found the real bug. `journal_append` moved `state->epoch` to the resume epoch, so a fresh boot emitted 16,17,18,19 instead of 0..3 (source: the failing check's `before_cut == 3`). Now `append` only records resume/lease_end, boot sets epoch+key itself, and `next_payload` renews at the lease boundary only. Also tidied the unused `state` parameter of `journal_page_invalid`.
Expect: all 20 sample checks, then the twin sees the fleet, the clone, the replay, and tag 1 recovering.
Result: all 20 checks pass locally.
Feeling: confidence 4/5, frustration 1/5. Relieved.
Next: run the twin and read the report.

## Block 2, runs 1-4 (~min 30)
Doing: ran the twin four times. Added DBG prints in boot, reserve, next_payload.
Result: all crypto checks pass on the real suite too and most recovery checks pass. But "RAM advances inside one reserved lease", page rollover, 2000 epochs and "every durable record has exactly one final commit" fail with "a call before this check failed (status -1)". Logs show exactly two emits (epochs 0, 1) and then no third entry into `next_payload`, so the failure is raised by the fixture between calls, before my function is called again. The lease and resume values in my prints look correct to me (16, then 32 on clean recovery, 64 after a torn record).
Feeling: confidence 2/5, frustration 4/5. Of, the same failure everywhere and my prints show nothing wrong.
Next: print before the NULL guard, and consider that the fixture verifies each emitted payload and rejects the call it dislikes.
BLOCK DONE

## Block 3, run 5 (~min 20)
Doing: took hint 7; it matches my lease logic. To test the "fixture verifies every payload" idea I made `next_payload` verify its own output and ran `check` with 2000 and then 20 iterations.
Result: every emitted payload from epoch 1 on failed my own verify. Cause: I ratcheted `state->epoch_key` in place and then overwrote it with the unused, all-zero local `next`. Removed the memcpy. All 20 sample checks pass again. Also proved with 2000 local iterations that a full run makes 125 records and exactly one erase, as the reference does.
Feeling: confidence 4/5, frustration 2/5. A silent logic bug, but now I know the pattern of the failure.
Next: run the twin.
BLOCK DONE

## Block 3, run 6 (~min 38)
Doing: run got 131/139. All remaining failures are page rollover and long runs. Found my rollover was wrong: the next slot after page 0 slot 101 is offset 4096 (the last 16 bytes stay erased), and I erased the page that held the newest record and never erased the page I moved to. Rewrote reserve around a physical cursor set by scan/append and fixed the erase rule. Also switched scan to compare generations instead of slot numbers.
Result: compile fix for the cursor declaration; out of `check` uses for this block, so the 2000-epoch local run is still unverified.
Feeling: confidence 3/5, frustration 3/5. The logic feels better but untested.
Next: run `check` with 2000 iterations first thing next block.
BLOCK DONE

## Block 4, run 7 (~min 25)
Doing: the 2000-epoch local run showed 250 writes but 0 erases, so my rollover never erased. Reworked `journal_reserve` to derive page/slot from the physical cursor modulo the two pages and to erase the other page at every page turn, skipping the erase on a fresh state.
Result: 2000 epochs now give 250 writes and exactly one erase, like the reference says. The two remaining local FAILs are only the 256-epoch caps I left in the sample while looping 2000; I restored the loop and removed the prints.
Feeling: confidence 4/5, frustration 2/5.
Next: run the twin on the real suite.
BLOCK DONE

## Block 4, run 8 (~min 38)
Doing: ran the twin after the rollover rewrite.
Result: still 131/139, the same eight rollover/endurance rows, and "torn body at page rollover aborts reservation" passes while "page rollover commits first record on the other page" fails. Locally the same code gives 250 writes and one erase over 2000 epochs, so the engine is fine but something about the fixture's own pre-filled page trips a call into -1.
Feeling: confidence 2/5, frustration 4/5. Of, I can reproduce the endurance numbers locally but not the hidden one.
Next: take hint 8? No, first Next: run the twin.
BLOCK DONE

## Block 5, runs 9-11 (~min 35)
Doing: took hint 6 and re-read the slot rule. Logs showed a fresh boot wrote its first record at page 1 slot 0 instead of page 0 slot 0, so the fixture (which fills page 0) was always one page off. Fixed the fresh case to page 0 slot 0. Then replaced the "is this slot erased" probe with a forward scan for the first fully erased slot, and added a per-page "already erased" marker so a page turn erases the other page exactly once.
Result: locally 2000 epochs give 250 writes and exactly one erase, like the reference. Sample passes.
Feeling: confidence 4/5, frustration 2/5. The offset bug was embarrassing but the logs made it obvious.
Next: run the twin.
BLOCK DONE

## Block 5, run 12 (~min 38)
Doing: took hint 8 as a check on the wear rules, then ran the twin.
Result: still the same eight rows, no change. Hint 8 confirms one record per lease and erasing the other page only when the current page is full, which is what the code does.
Feeling: confidence 2/5, frustration 4/5. Same eight rows for three runs now and my prints all look correct.
Next: print the reserve decision only in the rollover case again and look at the fixture's call pattern around the page boundary.
BLOCK DONE

## Block 6, runs 13-14 (~min 34)
Doing: printed page-turn decisions and the bytes of a failed slot.
Result: the slot content I want is correct (`52 54 53 47` = magic is already there), yet the body write still returns -1, so the harness rejects the write itself: the fixture tears the 2nd and 3rd write on purpose. My renewal propagates that -1 up through `next_payload`, and the fixture's fill loop breaks on it.
Feeling: confidence 2/5, frustration 4/5, time is almost up. Big lesson: the suite is 139 checks and I pass 131, all persistence basics and every crypto vector.
Next: on retry, skip the torn slot instead of retrying it (scan already skips, so check the lease bookkeeping after a -1).
BLOCK DONE