# Journal of Cristian Neagu

## Block 1, start (~min 0)
Looked at problem and starter. Level 1 journal only 64 records, single page, only restores wrong count. I rewrote journal.c to two 32-record pages, replay valid records by seq, copy all 16 PINs + wrong/tampered as REC_COPY records at turnover (source: problem.md "journal", vault.h record types). Cut during erase/copy seems okay because copy values are same state. Going to run check.
Feeling: confidence 3/5, frustration 2/5. Write was a lot of lines, block clock jumped to ~36 min already.
Next: check native tests, then lock.c (tamper, PIN change, lockout timers).
## Block 1, check 1
Result: samples passed, journal test failed after record 31 (wrong 30 vs 31, PIN factory). Realized I forgot page offset in write_record, so turnover copies wrote over page 0. Fixed address to use j->mine[0]. check 2: all passed, 200 records plus PIN/tamper.
Feeling: confidence 4/5, frustration 2/5. Stupid off-by-page, but quick fix. Out of typed lines for this block (91/100), lock.c next block.
BLOCK DONE

## Block 2, start (~min 36)
Implemented lock.c: reads op, handles tamper (locks all except manager OPEN), PIN change stored in journal, uses state.pin for compare, lid timer 15ms filter + 100ms tamper mark, timer min for bolt/lid/tamper. 59 typed lines.
Expect: build, answers, bolt, lockout, battery, pin-change mostly; maybe tamper or journal-cuts red.
Next: run-twin.
## Block 2, run 1 result
13/14 checks pass! Only tamper red: first entry after lid open at 550.390s expected LOCKED got OPEN. My lid_open flag was probably stuck true from earlier bounces, so later open event did nothing. Changed open branch to always restart lid_start/lid_real. Rerun.
Feeling: confidence 4/5, frustration 3/5. So close to all green; hoping this one flag fix is it.
## Block 2, hint 10 + run 2
Took hint 10. My two-stage lid timer was overcomplicated and missed a long opening after a previous tamper was cleared. Replaced with hint's scheme: on open set lid_check=now+10, on close mark if check time passed then cancel. 10ms > 5ms bounce, <25ms real, <100ms allowed. Rerun.
## Block 2, run 3 result (~min 65)
All 14 checks green, 29/29 points! tamper passed 87/87, wear 16.9 entries/erase, others all pass.
Feeling: confidence 5/5, frustration 1/5. Good pizza money. I would've stopped after first run if lockout hadn't kept the tamper bug hidden.
Next: done, feedback.
BLOCK DONE

