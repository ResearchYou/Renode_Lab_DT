# Journal of Ana Georgescu

## Block 1, start (min 0)
Read problem.md and all headers/stubs in one pass. Starter is clean Zephyr plumbing, 8 stub .c files. Plan: codec -> supervision -> inputs -> twohand first, then stroke/scan/valvemon/crossmon in later blocks. Typing allowance is tight (240 hard), so compact C and use check after the first module batch.

## Block 1 end (~min 57)
Did: implemented pg_codec.c, supervision.c, inputs.c; compacted lines to fit 240 allowance. Ran sample check.
Result: codec, supervision, inputs sample checks all PASS (10/10 among them); 14 remaining failures are the still-stubbed modules. Notes: no Renode run yet, only native check.
Feeling: confidence 4/5, momentum good; typing budget consumed faster than expected (228 lines = 57 min). Next block: twohand.c and valvemon.c, then stroke/scan/crossmon.
BLOCK DONE

## Block 2 start (min 57)
Plan: twohand, valvemon, crossmon, stroke. Scan next block. Keep code compact to stay under 240 lines.

## Block 2 end (~min 116)
Did: implemented twohand.c, valvemon.c, crossmon.c, stroke.c; compacted to 235/240 lines.
Result: sample check 17/24 pass; all seven remaining fails are scan-related (scan.c still stub) plus normal cycle/O8 depend on scan. valvemon/crossmon/twohand sample checks pass. Feeling 4/5. Next: scan.c wiring, then first run-twin.
BLOCK DONE

## Block 3 start (min 116)
Implement scan.c connecting all modules, then run sample check and first twin run.

## Block 4 start (min 146)
Native check passed 24/24. Running twin to test MUTED timer/DWELL change against production/O9.

## Block 4 end (min 176)
Result: run-twin PASS 15/15, score 100/100, native 148/148; strokes_P=7; dwell measured 425.0/428.9/422.0 ms. Fixed last failure by keeping VALVE_DOWN on in DWELL while BDC bit is still false (timer fallback after 200 ms in MUTED), so ram doesn't stop at p~396 before BDC.
Mentor notes: main realism wrinkle is the plant slow-down cam moving 6 mm at 10 mm/s (600 ms) while the validator expects a 350-500 ms mute-to-upstroke dwell, so the reference behavior relies on the 200 ms MUTED timer fallback rather than waiting for the BDC bit; worth explaining to students. Also input antivalent NO/NC 3 ms transition and hidden native supervision expectations (pg_sup_ok excludes passivation, timeout resync waits for reset edge) tripped me up briefly.
BLOCK DONE

## Block 3 end (~min 146)
Did: scan.c complete; sample pass 24/24; twin runs: 6/15 -> 13/15 -> debug. Fixed sup timeout poll, pg_sup_ok, mute precedence. Remaining: P mid-stroke stop at 29.28 (O9 collision, cycle timing too slow in MUTED 600ms), no dwell interval measured. Suspect MUTE_ZONE->upstroke should be ~425ms (200ms in MUTED then DWELL): changed MUTED->DWELL on BDC OR PG_DWELL_MS timer, DWELL 200ms; removed debug status overrides. Check command went background at block end; will verify next block before run-twin.
BLOCK DONE

## Block 3, after check
Did: wrote scan.c; sample check SUMMARY pass=24 fail=0. Expect twin may still show timing/reaction failures. Running twin now.

