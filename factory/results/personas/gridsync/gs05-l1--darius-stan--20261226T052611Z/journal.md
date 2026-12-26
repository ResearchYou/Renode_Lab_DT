# Journal of Darius Stan

## Block 1, before run 1 (~min 0)
Skimmed problem, went straight to the table in section 3. Wrote ptp_parse and ptp_build_delay_req reading big-endian fields (source: problem.md section 3). Not my language, lots of types, but it's just byte shuffling.
Expect: host sample messages pass, maybe exchange fails because it's still TODO.
Feeling: tired 3/5, confidence 3/5. Saturday night and this is C...
Next: run-twin to see what the verdict says.

## Block 1, run 1 result (~min 38)
Result: build PASS, trusted-inputs PASS, but host tests 34/56. parse-sync and parse-announce failed, build-delay-req returned nothing, exchange tests still stubs. I typed too much and got the 40-line allowance warning first (two rejections before the run started, had to undo some code). That wasted time and cost 38 minutes.
Feeling: confidence 2/5, frustration 4/5. Classic on-the-judge: submit, compiler says stuff, fix one thing. It says parse-sync returned 0 but still fails, probably time field is expected on Sync too (source: problem.md section 3 table "a time"). I didn't fill Announce fields either.
Next: parse time for Sync/Announce, fill announce fields, write build_delay_req. Careful with typed lines.

## Block 2, before run 2 (~min 38)
Fixed time parsing for Sync/Announce and filled announce fields, plus wrote build_delay_req (source: problem.md section 3 and run 1 failure list). Stayed at 18 typed lines this time.
Expect: parse and build host tests green, exchange still failing.
Feeling: confidence 3/5, still tired.

## Block 2, run 2 result (~min 58)
Result: parse and build are green now (37/56). Exchange tests still failing because exchange.c is stubs.
Feeling: good, the judge accepts my parsing. But I keep typing too many lines and hit the 40-line cap again; had to delete delay-resp handling and move it to the next block.
Next: finish exchange (sent/sample/offset and delay resp).

## Block 2, before run 3 (~min 78)
Wrote exchange_start and Sync/Follow_Up matching, keep state in struct. Delay_Resp, sent, sample, offset still stubs; block at 40 typed lines (costs 40 min).
Expect: still fails host overall, but should compile.
Feeling: tired 2/5, frustration 3/5, the line allowance is annoying.

## Block 3 (~min 78-118)
Result: wrote Delay_Resp matching and started exchange_sent/sample/offset, but fought the 40-line allowance again and ended up deleting exchange_start and the helper functions to fit the block. No run this block (wouldn't link). This allowance is like code golf and I'm losing.
Feeling: confidence 2/5, frustration 4/5. Tired, it's late.
Next: put back exchange_start, sync_corr, answered, sent/sample/offset and run.

## Block 3 real, before run 4 (~min 78)
Put exchange back together with sent/sample/offset. Also wrote servo as a PI controller (first sample steps by -offset, then rate = -(6*offset + 4*integral), integral dt 0.125s) and quality locks after 16 good samples under 400ns, unlocks over 700ns (source: problem.md section 5). 36 typed lines.
Expect: host tests all green, simulation runs, maybe accuracy/thermal off if gains bad.
Feeling: hope this works, fingers crossed.

## Block 3, run 4 result (~min 114)
Result: ALL GREEN 22/22. Host 56/56. LOCKED by 6.36 s, errors 0.064 us quiet and 0.141 us thermal, no jump, rate error 0.77 ppm, 6-8 requests per second. First try on the servo and quality!
Feeling: confidence 5/5, relief 5/5. Cool sim tho. The C was annoying but the PI logic is just Codeforces math.

BLOCK DONE

