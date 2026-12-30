# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md fully once and skimmed all starter sources + host tests. Level 1 is a 64-record linear log; level 2 wants two 128-word pages (32 records each), turnover, tamper mark, PIN images, atomic cut safety and wear >=15 entries/erase. Renode README has an outdated store range (says 0..4095, problem says 0..255) and omits erased values/op/result CHANGE; minor doc drift, real hardware wouldn't behave like this hub's torn-write semantics.

Design notes (before coding):
- Pages alternate. Each record keeps 4 words with CRC last, so a torn word or torn CRC leaves the record invalid and the previous state available.
- At turnover: erase the inactive page, write 8 pin-pair snapshot copies (all 16 PINs, 24-bit, 0xFFFFFF empty sentinel) + one control copy carrying wrong+tampered, then continue with events. The control record acts as commit: a page starting with REC_COPY is only accepted when records 0..8 are all valid. Otherwise old page is still authoritative.
- Page selection: scan valid prefix from record 0 on each page, take the newer committed state by sequence. Torn erase leaves only second-half stale records, which are ignored because record 0 is erased.
- Events: REC_TRY/OPEN/TAMPER carry wrong and tampered; REC_PIN carries slot + 24-bit PIN + tampered + small wrong (lock always has wrong=0 on CHANGED).
- lock.c: tamper marked at lid_open+100ms via lock_next_ms/lock_tick; short <=5ms pulses cancel, >=25ms keeps deadline. Manager OPEN clears tamper. PIN change reads HUB_NEW and logs REC_PIN. Wrong path identical for all wrong PINs/empty slots (pin_equal already branchless).
Next: write journal.c and lock.c, run native check.

## Block 1, before run 1 (~min 34)
Did: implemented two-page journal with snapshot/commit turnover, tamper and PIN events; lock.c with lid timer, manager override, PIN change. Native check passes (200-record journal test, samples).
Expect: build/native/trusted green; most level 1 checks green; tamper/pin-change/journal-cuts maybe catch edge cases.
Note: first write overshot block allowance (206 lines); compacted code to 137 lines so check/run allowed. Block will cost ~34 min due to pace.
Next: run-twin.

## Block 1, run 1 result (~min 36)
Result: build/trusted pass; host journal cuts fail at torn-word-3/4: journal_open returns an older wrong count (11 vs 14, 1000004 vs 1000006). Cause: after a torn record I reused its slot (store only clears bits) and stopped scanning at the first torn record, so later valid records were lost. Fixed scan_page to scan all 32 slots, skip torn/invalid slots, find the last used slot and replay valid records after holes.
Next: run-twin again (run 2).

## Block 1, run 2 result (~min 38)
Result: 13/14 checks pass, 26/29. Only tamper fails: at 337.32 s manager (slot 15) with wrong PIN, 0 wrong before, 150 ms after a >=25 ms lid opening; expected WRONG, got LOCKED. Re-read spec: exception for manager OPEN entry means treated as always (normal), not just right case; wrong manager PIN should answer WRONG and count. Fixed tampered branch so manager OPEN runs normal right/wrong path; only right clears the mark.
Feeling: confident 4/5; sim matches real flash-log intuition after torn-slot fix. Renode doc still stale on store size.
Next: run-twin (run 3).

## Block 1, run 3 result (~min 40)
Result: 13/14, 26/29. Tamper now 1 of 87 wrong: at 544.14 s slot 11 right PIN expected LOCKED, got OPEN; lid had opened >=25 ms at 543.04 s. Likely a battery cut at/just after the 100 ms mark tore my REC_TAMPER write, or the timer raced the cut. Rule allows tampering marked already when battery goes <100 ms after opening; since a >=25 ms opening is itself tampering, mark at 25 ms (short <=5 ms still cancels). Changed TAMPER_MS 100 -> 25.
Next: run-twin (run 4).

## Block 1, run 4 result (~min 42)
Result: PASS 29/29, 14/14 checks. 408 entries, 17 erases, 24 entries/erase (>=15). Constant-time 0.00 instr difference, tamper 87/87, journal cuts 350/350, pin change 370/370.

Mentor notes (realism / what students will struggle with):
- Torn-word semantics (upper 16 bits remain, programming only clears bits) are realistic for NOR flash, but the hub's "cut inside erase leaves second half old" and word-granular torn writes are a simplified model; real nRF52840 flash writes are word-aligned with NVMC and erasing is per page, no half-page tear.
- Renode README is stale: says store address 0..4095 (actual 0..255 via two pages), omits HUB_NV_ERASE value semantics/torn behavior, HUB_OP/HUB_NEW and HUB_CHANGED; students reading only renode/README will be confused.
- Biggest trap for students: reusing a torn record slot (bits only clear) and scanning only until first invalid CRC; must skip torn slots and scan all. Also manager OPEN exception on tampered lock = normal right/wrong handling, not LOCKED-for-wrong.
- Tamper timing: 100 ms deadline plus cut-at-100ms requires either early persistence once opening >=25 ms or very careful ordering; I mark at 25 ms, which the spec permits ("may be marked or not" before 100 ms on cut), but the rule wording could be clearer.
- Host tests were fast and diagnostic (case names + expected wrong/pin), good for students; twin run ~66 s.
No hints used.

BLOCK DONE