# Journal of Cristian Neagu

## Block 1, run 1 (~min 8)
Did: copied the 50 Hz notch pattern for 150 and 250 Hz in one cascade (source: notch.c starter + problem.md table), implemented the linear gain ramp with 64-bit product and saturate after gain (source: problem.md section 4), and in engine.c passed codec_gain's value per half and handle CODEC_LOST by zeroing all of tx (source: problem.md power cut section, renode/README.md). Need the ISR to remember the gain and the lost bit so a cut mid-work doesn't get overwritten.
Expect: build ok, native tests pass, most checks green; maybe rough on ramp or power cut timing.
Feeling: awake but it's 2 a.m., confidence 3/5, rushing for green checks.
Next: run-twin and read first red check.

## Block 1, run 1 result (~min 11)
Result: all 13 checks green on first run, 26/26 points, 117/117 host cases. Hum at -52.3 dBFS, ramp error -91.0 dBFS, power cuts clean.
Feeling: great, lazy shortcut paid off. Confidence 5/5, frustration 1/5. Reading the report only needed the green lines this time.
Next: done, take the points and pizza.

BLOCK DONE