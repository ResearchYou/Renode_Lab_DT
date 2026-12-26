# Journal of Ioana Popescu

## Block 1, before run 1 (~min 3)
Read problem.md once top to bottom, then section 3 and 7. Start with bmca_compare and the masters table (source: problem.md section 7). I put a table of 16 entries in state.h with last announce time and expire after 2200 ms so one lost Announce does not kill the master but 2.5 s does.
Expect: build passes, native-tests may fail on filter and hold/lost because I haven't touched them. Maybe the level 1 behavior still works.

## Block 1, before run 2 (~min 10)
Result of run 1: build and trusted-inputs pass; host suite fails on filter only (filter-00 etc: got 1292, expected -305). So my BMCA and masters table seem to pass their host cases. Good.
Doing: filter now stores last 9 raw offsets (exchange_offset - asymmetry) and returns the median once it has 5; asymmetry subtracted per section 2/glossary (source: problem.md section 2 and glossary "cable asymmetry"). servo_hold returns integral_ppb, quality_lost returns HOLDOVER if locked else UNSYNC (source: problem.md section 4 and 6).
Expect: filter cases pass, hold/lost pass, simulation runs.
Feeling: confidence 3/5, a bit rushed because I typed a lot in one block.

## Block 1, before run 3 (~min 35)
Result of run 2: host suite 115/115 pass, simulation runs to 85 s, but no node ever says LOCKED. Report shows offset jumping around ±50 us every second and rate swinging ±100000 ppb; looking at main.c printk (source: src/main.c) it is the servo oscillating. I think my 9-sample median adds too much delay to the PI loop. Changed window to 5 samples (still median so one or two late messages do not move it).
Expect: offset shrinks and stays small in quiet time, LOCKED appears, maybe congestion later still okay.
Feeling: confidence 2/5, frustration 2/5, nu inteleg de ce oscileaza asa tare.

## Block 1, after run 3 (~min 40)
Result: all 15 checks pass, 31/31 points. LOCKED at 6.73 s, largest quiet error 0.057 us, congestion 0.183 us, holdover 0.857 us, recovery 2.93 s. Changing the median window from 9 to 5 stopped the oscillation and the host suite still passes 115/115.
Feeling: relieved, confidence 5/5. The median delay was the problem, not the BMCA. Interesting that 9 points was too much lag for the PI servo.
Next: nothing needed, the lab passes. Maybe read the glossary once more for the exam.
BLOCK DONE

