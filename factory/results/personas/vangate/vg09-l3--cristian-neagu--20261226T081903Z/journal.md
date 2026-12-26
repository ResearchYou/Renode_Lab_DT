# Journal of Cristian Neagu

## Block 1, run 1 (~min 5)
Doing: read the level 3 TODOs in gw_uds.c and filled them in: S3/lockout expiry in gw_uds_tick, 27 01 seed xorshift, 27 02 key check + 3-strike 2s lockout, 2E D010 with session/unlock/DID/length checks (source: problem.md "Level 3"). Kept it in one file, copied the validation order from the spec.
Expect: native-tests green for the 27/2E cases, shift mostly green.
Result: not run yet; first attempt was refused for 107 typed lines vs 100 allowance, compacted a few if lines to fit.
Feeling: confidence 3/5, a bit annoyed at the line budget; the starter already looked complete for levels 1-2 so only these TODOs were left.
Next: run-twin and read the report.

## Block 1, run 1 result (~min 36)
Result: first run all green, 26/26, 15/15 checks. Seed/key, lockout, S3 and 2E all passed on the first try.
Feeling: confidence 5/5, pretty happy; the 100-line block allowance was the only friction, had to squash some if lines before run-twin would start.
Next: done.
BLOCK DONE

