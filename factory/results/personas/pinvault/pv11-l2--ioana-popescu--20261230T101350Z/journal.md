# Journal of Ioana Popescu

## Block 1 (~min 0-20)
Read problem.md once from top to bottom, then skimmed vault.h, vault_hub.h, lock.c and journal.c.
The starter writes records without wrapping pages and only restores wrong. Also lock_lid is empty and HUB_OP is ignored.
I ran the twin on the untouched starter: build PASS, host suite FAIL (journal cases after 64 records, pin_equal/policy cases mostly fine), simulation not run.
Feeling: confidence 2/5, a bit overwhelmed by the two-page erase/cut rules. Next: draw the two pages and write the journal carefully, one block at a time.
## Block 2 (~min 20-54)
Started rewriting journal.c: added the two-page record collector, record header with tampered bit, and put_rec writing CRC last. Old journal_open/append are still there, so the file should still compile until I replace them next block.
Feeling: confidence 2/5, worried about staying under the typing allowance; I have to work in small pieces. Next: replace journal_open with sorting/replay over both pages.
## Block 3 (~min 54-81)
Replaced journal_open with sorting of valid records over both pages and replay of wrong/tampered/PIN, plus choosing the active page and next slot. Ran check: samples pass, journal still fails after record 1 because journal_append is still the old one (does not write tampered/PIN yet).
Feeling: confidence 2/5, glad it compiles. Next: write journal_append with turnover copying changed PINs and erasing the old page.
## Block 4 (~min 81-107)
Finished journal_append with turnover copying changed PINs (or REC_COPY if none), erasing the destination if needed and erasing the old page. check passed the 200-record test. Ran twin: all journal cut checks, wear (34.6 entries/erase), lockout and constant-time pass; only tamper and PIN change checks fail because lock.c is still level 1.
Feeling: confidence 4/5, the journal seems to work. Next: implement HUB_OP change, tampered manager override, and lid debounce/tamper timing in lock.c.
## Block 5 (~min 107-137)
Changed lock_entry to use state.pin, handle HUB_OP_CHANGE by reading HUB_NEW and appending REC_PIN, and made a tampered lock answer LOCKED except a right manager OPEN which clears the mark. Added handle_wrong/open_bolt helpers and reset lid state on boot. lock_lid/lock_tick are still mostly level 1.
Feeling: confidence 3/5, still need the lid 25 ms / 100 ms timing.
## Block 6 (~min 139-167)
Finished lid timing: short bounces <=5 ms ignored, openings >=25 ms confirmed, and tamper mark written early but only locks entries 100 ms after opening (so a cut at exactly 100 ms keeps the mark). Ran twin: 14/14 checks pass, 29/29 points.
Feeling: confidence 5/5, relieved. I understand now why the journal copies the changed PINs and erases the old page only after the snapshot.
BLOCK DONE

