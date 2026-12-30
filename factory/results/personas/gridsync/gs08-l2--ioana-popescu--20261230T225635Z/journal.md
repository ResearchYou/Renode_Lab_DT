# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md once. Level 2 adds five things: bmca_compare, masters_announce/best, filter_offset, servo_hold, quality_lost. I understood the BMCA part best (compare fields in order, smaller wins), so I follow section 7 and start with src/bmca.c and the masters table in state.h.
Feeling: nervous 3/5, but the field order is clear from section 3.
Next: write the masters table, then use check to see compile errors.

## Block 1, check 1 (~min 40)
Doing: implemented bmca_compare, masters_announce, masters_best with an 8-entry table and a 2000 ms timeout (source: problem.md section 3 and 4; "end the wait at 2.3 s or earlier"). Typed 50 lines, the whole allowance, so the block costs 40 minutes. Ouch, I need to be slower with typing.
Result: check passes both BMCA sample tests; the only failure is "offset with a cable that is not symmetric: got 2200, want 1200", which is filter.c still being level 1. Everything else (parse, exchange) passes.
Feeling: confidence 3/5, annoyed at myself for burning the typing allowance; the master table worked first try.
Next: subtract asymmetry in filter_offset and add a median for late messages.
BLOCK DONE

## Block 2, start (~min 40)
Doing: the asymmetry sign is given in problem.md section 8: offset = (ms-sm)/2 - asymmetry. For late messages section 2 says at most two of any eight in one direction wait, so I will keep the last 5 offsets and return their median. With 5 values, two late ones cannot move the median off the good ones.
Expect: the cable offset test gives 1200.
Next: write filter.c and state.h.

## Block 2, check 2 (~min 50)
Doing: also filled in servo_hold (return learned integral, not the last rate with the proportional term) and quality_lost (HOLDOVER only if it was locked, and clear locked so it must re-earn it after return). Added a holdover flag to struct quality.
Result: check passes all 16 sample tests, 0 failed.
Feeling: confidence 3/5; sample tests are green but the median adds lag and I worry the PI gains will swing.
Next: first run-twin to see the simulation checks.

## Block 2, run 1 (~min 65)
Doing: ran run-twin with the 5-sample median filter, asymmetry subtracted, servo_hold = integral_ppb, quality_lost = HOLDOVER after locked.
Result: PASS 31/31, 15/15 checks. Host 115/115. Acquire 7.29 s; thermal max 0.252 us; congestion max 0.192 us; holdover max 0.509 us; recovery slowest 2.02 s. No jump, rate error max 1.89 ppm.
Feeling: relieved and surprised it all went green on the first full run; confidence 5/5. I was worried about the median lag but the servo stayed calm.
Next: I'm done with the tasks; write feedback.json.
BLOCK DONE

