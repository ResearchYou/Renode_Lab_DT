# Journal of Darius Stan

## Block 1 (~min 0-20)
Skimmed problem.md for the examples and the checklist. It is a lot of text, mostly words. I get that we need to fill 5 functions (bmca, filter, servo_hold, quality_lost), and there are sample tests in firmware/tests/test_samples.c with the exact numbers to match.

Did: put `bmca_compare` (compare the six fields in order, smaller wins, identity with memcmp) and `masters_announce` (table of 16, store source id, announce data and time) into src/bmca.c, plus structs in src/state.h. Source: problem.md section 3 and test_samples.c line 78.
Expect: compiles; masters_best still returns false so probably no green checks yet.
Feeling: confidence 2/5, frustration 3/5. C structs and headers are weird, but the comparison logic is easy from Python.
Next: write masters_best with a timeout (I read 2.0 s in problem.md section 4 - one lost announce is 1.0 s gap, holdover must be before 2.5 s), then the filter.

BLOCK DONE

## Block 2, run 1 (~min 34-72)
Did: finished `masters_best` (skip entries older than 2000 ms, pick with bmca_compare) and `filter_offset` (window of 5 offsets, sort, return median; subtract asymmetry: exchange_offset(in) - asymmetry_ns, source: problem.md section 8 and test_samples.c line 80-85). Source for timeout: problem.md section 4.
Expect: host tests pass except holdover since servo_hold and quality_lost are still TODO.
Result: 113/115 host cases right - only "hold-rate: expected the learned rate is kept: below -400 ppb, got 0" and "lost-after-lock: expected 2 (HOLDOVER), got 0" fail. Build and trusted-inputs green. Simulation not run yet because host suite fails.
Feeling: confidence 3/5, frustration 2/5. So close! Two tiny functions left.
Next: servo_hold should return s->integral_ppb and quality_lost should return GC_HOLDOVER when q->locked (else GC_UNSYNC), then submit again.

BLOCK DONE

## Block 3, run 2 (~min 72-92)
Did: `servo_hold` returns `(int32_t)s->integral_ppb` (the learned crystal rate, not 0); `quality_lost` returns `GC_HOLDOVER` if `q->locked`, else `GC_UNSYNC`. Source: run-01 log error messages and problem.md glossary "HOLDOVER".
Expect: host suite all green, then the twin actually runs.
Result: 115/115 host, and ALL 31/31 points, 15/15 checks, 13/13 task checks PASS! Largest error 0.468 us in holdover, LOCKED 100%, best-master good, no step, recovery 1.02 s.
Feeling: confidence 5/5, frustration 1/5. Cool sim. Way less painful than expected once the examples showed the exact numbers.
Next: done.

BLOCK DONE