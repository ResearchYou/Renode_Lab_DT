# Andrei Ionescu — session journal

## Block 1, start (~min 0)
Read the starter code first: journal.c is a flat 64-record log, lock.c has TODOs for the lid and HUB_OP, policy/pin_check look done. Then skimmed problem.md: two pages of 32 records, erase/turnover, torn writes, tamper, PIN change, wear >= 15 entries per erase. Feels like a flash log problem from work, no Zephyr magic needed in journal.c. Plan: rewrite journal.c with two alternating pages + REC_PIN snapshot at turnover, then lock.c.

## Block 1, journal rewrite (~min 35)
Doing: replaced journal.c with two 32-record pages, REC_COPY snapshot of changed PINs + state commit at turnover, erased other page, torn records skipped via CRC, want >=15 entries/erase.
Expect: test_journal keeps 200 records, PIN and tamper; samples pass.
Result: first compile failed on NULL (no stddef.h), fixed to 0. `check` then printed all samples passed and "the journal kept 200 records, a PIN and the mark of a tampering". Typing went over the 70-line pace (128 lines), so this block costs ~36.6 min.
Feeling: confidence 4/5, annoyance 2/5 at the line-counting friction. The log design seems sound; torn erase leaves old second half but active page has higher seq.
Next: lock.c — lid debounce, tamper + manager exception, PIN change with HUB_OP/HUB_NEW, compare against journal PIN. Then run-twin.
BLOCK DONE

## Block 2, lock.c (~min 57)
Doing: rewrote lock.c: entry compares against state.pin[slot], handles HUB_OP_CHANGE (reads HUB_NEW, REC_PIN before CHANGED, bolt untouched), tampered lock answers LOCKED except manager OP_OPEN (right clears mark, wrong counts), lid pulse timer 25 ms via lock_next_ms/lock_tick, REC_TAMPER persisted at 25 ms, bolt timing unchanged.
Expect: native check still passes; first twin run mostly green, maybe a corner in tamper/turnover.
Result: check is green (samples + 200-record journal).
Feeling: confidence 4/5, curious how the twin's cuts hit the turnover snapshot.
Next: run-twin.

## Block 2, run 1 (~min 60)
Doing: ran the twin on the journal + lock implementation.
Result: all 14 checks green, 29/29 points, task 12/12. 411 entries answered, constant-time difference 0.00 instructions, wear 33.2 entries per erase (12 erases over 398 entries), tamper/PIN-change/journal cuts all pass.
Feeling: confidence 5/5, very satisfied — first twin run and everything passes. Zephyr itself never really got in the way because the hardware abstraction is all in hub_read/hub_write; the hard part was the flash log like on STM32.
Next: done, write feedback.
BLOCK DONE