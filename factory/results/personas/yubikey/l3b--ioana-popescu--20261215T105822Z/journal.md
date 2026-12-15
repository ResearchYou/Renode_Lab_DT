# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the whole problem statement once (source: problem.md), then the starter main.c.
The replay rules and the flash driver are already there; the only TODOs are
`persist_state` and `restore_state`. They are called from `handle_auth` (after
the ring is updated) and from `main` right after boot (before the request loop).
Plan: one fixed-size record `{magic, counter, replay_count, replay_next, 8 x (nonce, challenge), magic}`,
about 71 words (284 bytes). After each accepted AUTH write the next record at
`FLASH_SECTOR_1_ADDR + record_index * 284`; scan the sector at boot for the last
record whose magic is good and copy it into the globals. Then erase sector 1
and write one fresh record back (as the comment asks for compaction), and on a
first boot (nothing found) just erase so the log starts clean.
Feeling: a bit nervous, the flash part is new to me but the driver is given so it
should be mostly about indexes.
Next: write the two functions.

## Block 1, run 1 (~min 18)
Doing: implemented persist_state (append one record with magic, seq, counter,
ring count/next, 8 nonce+challenge pairs, end magic; erase the sector and
restart from slot 0 when it is full) and restore_state (scan for the newest
valid record, load it, then erase and write the state back once; first boot
just erases). Source for the record format and the "erase, compact" advice:
the TODO comments in firmware/main.c.
Expect: the 24 checks should go green, and after the power cut at request 6
the ring should still know AUTH_FIRST..AUTH_103 and the counter continue from 4.
Result: run-twin did not run. It said the 99 lines I changed in this block
take about 79 minutes, which eats the whole 60-minute session, and that there
is no time left for a run.
Feeling: confidence 3/5, frustration 4/5. Of. I wrote everything in one go
(probably two or three times what fits in 20 minutes) and now the code is on
screen but I have not even seen it compile. I have not run it once and the
time is gone. Next time I would write one function, run, then the other one.
Next: nothing left to run this session - the code is in firmware/main.c
untested. If a next block existed I would check it compiles and run it once.

BLOCK DONE