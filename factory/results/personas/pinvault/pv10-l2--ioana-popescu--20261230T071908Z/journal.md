# Journal of Ioana Popescu

## Block 1, start (min 0)
Read problem.md from top to bottom once. Okay so this is level 2 of PinVault. The start is level 1 solution: lock.c and journal.c are the ones I have to fix. The journal only keeps the wrong count and stops after 64 records, and needs to keep tampering and changed PINs too, over two pages of 32 records, with erases and battery cuts in the middle. Also lock.c has lock_lid empty and does not check HUB_OP for PIN changes. There is a lot of text about torn writes and turnover. Honestly the two-pages part and "what is copied at a turnover" is not clear to me yet. The PIN change and tamper parts in lock.c look more familiar from C.

Plan: first run `check` to see what fails now, then read the journal test and try to understand the store layout. Do not touch main.c/hub.c because grader replaces them.

## Block 1, check 1 (~min 5)
Doing: ran `check` on the untouched starter.
Result: pin/policy samples pass, journal fails at record 1: tampered=0 and PIN slot 3 is still 123456 instead of 987654 (source: check output).
Feeling: confidence 2/5, a bit nervous. The failure is exactly what problem.md said journal.c forgets.

## Block 1, check 2 (~min 12)
Doing: I changed the record to also carry the tampered bit and the PIN of a REC_PIN record, and made journal_open restore them (source: vault.h record types and the test in firmware/tests/test_journal.c). I packed tampered into bit 15 of word 1 and the PIN into word 2, copying the starter's idea of putting wrong in the low bits.
Expect: tampered and the PIN come back after a cut.
Result: all samples pass, and the journal test now gets to record 63 then fails: wrong is 3e instead of 3f. So my fields work, now I hit the 64-record limit I was warned about.
Feeling: confidence 3/5, frustration 2/5. Good that the packing works, but nu inteleg yet how to use two pages without losing the old pins at turnover.

Next: re-read section 4 and 5 Journal/Wear, draw the two pages (hint 4 topic), then plan turnover and erase. I have used 8 of 25 typed lines this block, so writing the whole two-page journal now would be too much; I'll start fresh next block.

BLOCK DONE

## Block 2, hint 8 (~min 25)
I asked hint 8 because I had two failed checks on the journal. It says changed PINs must be copied into the new page before erasing the old one, and REC_COPY is for something kept at a turnover. A cut after the second of four copies must still use the old page until something written last marks the new page complete. That confirms my worry: I need a commit marker and I must copy changed pins.

Plan this block: rewrite journal_open to scan both pages, find the committed page, replay only that page's valid records in slot order, and set next after the last used slot. I will add turnover in the next block.

## Block 2, check 3 (~min 35)
Doing: rewrote journal_open (source: hint 8) with PAGE_RECORDS=32, commit marker in a REC_COPY record (slot 0xFE, magic word), scanning both pages and replaying only the committed page (or page 0 before any commit). The old journal_append is still writing straight across pages without copying or commit.
Expect: fail once page 0 reaches 32 records.
Result: all samples pass, journal test fails at record 31: wrong is 1e, expected 1f. Exactly page 0 full.
Feeling: confidence 3/5, frustration 2/5. The scan compiles and page 0 works, but I typed 38 lines this block so it cost me 30.4 min. Next block I only have 12 typed lines left under the 50 allowance in spirit, so I will write turnover in the next block carefully and start with the erase/copy/commit sequence.

Next: implement turnover in journal_append: when the active page is full, erase the other page, write REC_COPY with wrong/tamper, copy every changed PIN with REC_PIN, write the commit record last, then erase the old page.

BLOCK DONE

## Block 3, before check 4 (~min 50)
Doing: adding a put_record helper (the old append body) and turnover in journal_append. When the page is full (next is 32 or 64): erase the other page, write a REC_COPY carrying wrong/tamp, copy each PIN that differs from hub_read(HUB_PIN(slot)) as REC_PIN, write the commit REC_COPY last, then erase the old page. This follows hint 8 and the copy order I planned.
Expect: journal test passes 200 records with PIN and tamper intact.
Result: `check` exits 0: "the journal kept 200 records, a PIN and the mark of a tampering". Feel: big relief, confidence 4/5. So the turnover/copy/commit logic works on the host test.
Next: run the twin once to see where the whole firmware stands before touching lock.c. I expect tamper and pin-change checks to fail because lock.c still ignores HUB_OP and lock_lid is empty.

## Block 3, run 1 (~min 55)
Doing: running the twin on the current firmware.
Expect: build/native/tests maybe green, tamper and pin-change red.
Result: build and trusted-inputs pass, but native-tests fails ONE case out of 3478: "cut-9-after-32-8-journal_open: journal_open returned 11". Because the host suite failed, all 11 simulation checks were NOT RUN. So I don't even get to see tamper/pin-change yet.
Feeling: confidence 2/5, frustration 4/5. Of course it is one weird cut case after 32 records, right at turnover, and my own journal test does not pull the battery in the middle of word_program. Nu inteleg ce valoare 11 trebuia sa fie. I need to simulate cuts myself or think about the half-erased page and torn record.
Next: check what journal_open does when cut during erase/turnover; maybe add a cut loop to the host test next block. Also still need lock.c HUB_OP and lock_lid.

BLOCK DONE

## Block 4, cut debugging (~min 90)
Doing: wrote tests/test_cut.c (a store in RAM that tears a word at its lower 16 bits and half-erases the first 64 words, then tries cuts at every operation 1..700 over 75 events with PIN changes and a tamper). Hit a mismatch at cut 73 event 19, but that was my test changing two pins in one event while only passing slot 7 to REC_PIN. Fixed the test to change one pin per event; then all cuts passed, including across two turnovers.
Also took hint 7 (source: hint 7): a half-erased page can look free in its first half while old records are still in the second half; a page's first record must be whole for that page to be in force. I added a guard so a page whose slot-0 record is torn/invalid cannot set the commit flag.
Result: check 8 passes all samples, the journal 200-record test, and all cuts.
Feeling: confidence 3/5, still not sure if this fixes the grader's "cut-9-after-32-8-journal_open returned 11" case or if that was something else. I typed all 50 lines this block so it cost 40 minutes; I need to be more careful with typing next block.

Next: run the twin to see whether native-tests passes now; then implement lock_lid/HUB_OP in lock.c. I still have 5 hints and 17 runs.

BLOCK DONE

## Block 5, run 2 (~min 110)
Doing: running the twin after the journal first-record guard.
Expect: native-tests green now, then tamper and pin-change will be judged and fail because lock.c not done yet.