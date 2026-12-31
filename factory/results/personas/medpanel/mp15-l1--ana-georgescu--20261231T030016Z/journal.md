# Journal of Ana Georgescu

## Block 1, run 1 (~min 0)
Doing: read problem.md and header/pure tests once. Wrote all five pure functions (decode table via CW sequence 0,2,3,1; 30 ms debounce from first differing sample; threshold comparisons with >=/<=) and a 5 ms polling panel loop with 30 ms push debounce, quadrature decode per change, row writes only on change.
Expect: build, host tests, all runtime checks green; maybe some noise from encoder bounces cancelling out.
Result: 14/17. Only alarm failed: "ALARM NONE        ??pN??" — my NONE format string was only 18 chars, so I wrote 24 chars including 6 uninitialized bytes. Dumb snprintf width bug; the alarm condition logic and priority both passed.
Feeling: confidence 4/5, frustration 1/5. Otherwise clean first run.
Next: format NONE as 10 + 14 spaces using %*s and rerun.

## Block 1, run 2 (~min 29)
Doing: fixed ALARM NONE formatting to exactly 24 columns.
Result: 17/17, all 9 checks pass. Host suite 226/226, run completes at 20.71 s.
Feeling: confidence 5/5, frustration 0/5. Clean, realistic enough for level 1; polling at 5 ms with quadrature decode absorbed encoder bounce by net cancellation, and the 30 ms debounce handled push bounce cleanly.
Mentor notes: the display-write contract (short write leaves old bytes; must clear whole row) is the classic student trap — I hit it myself with an uninitialized tail. Students will also need the trip-at-threshold direction (>= vs >) and will likely use the push press edge, not both edges, to toggle S. Real hardware difference: on a real STM32 polling PC0..PC4 without input synchronizers/filters would see much noisier edges; the twin gives identical reads and the 5 ms poll happens to miss most bounces, so debounce behaviour is not really stressed. Encoder direction and bounce cancellation worked without any explicit encoder debounce.
Next: session solved.

