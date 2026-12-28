# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first (main.c, quakenet.c, headers) — level 1 is already filled in. Then skimmed problem.md level 2: parser resilient to junk, detector confirmation longer (bench uses 140 samples), PICK peak, Pd/AMP. This is mostly state machines and DSP; I know STA/LTA from the datasheet and IIR biquads. Copying the level-2 header/tests and implementing everything before first run. Confidence 4/5, annoyed at having to replace the working parser instead of fixing one bug.
Result: wrote parser (sliding 14-byte window), 140-sample confirmation, peak history, two 0.75 Hz high-pass sections for Pd, wired PICK peak and AMP. Tried `check` twice: the test wrapper pointing at ../../problem/level2/test_level2.c failed because the check sandbox only has firmware/. The editor/check counter also says 126 typed lines this block, 35.7 minutes billed; copying the whole supplied test file would blow the block allowance, so I will paste a compact equivalent test file in the next block.
Feeling: confidence 3/5, frustration 3/5 at toolchain sandbox path weirdness and the line counter.
Next: put the real/compact test_level2.c in firmware/tests, run check, then a network run.
BLOCK DONE

## Block 2, start (~min 36)
Doing: replaced the broken test wrapper with a compact local copy of the level-2 host tests (same cases, fewer lines) so `check` can compile inside its firmware-only sandbox.
Expect: parser/peak/displacement pass; maybe detector burst or Pd filter needs tuning.
Feeling: confidence 3/5, irritation 4/5 at the test-copy line tax.
Result: check failed: parser never matched (CRC bytes are big-endian; I used little-endian qn_get_u16), and Pd was 0 (forgot mg-to-um/s^2 factor 9806.65). Fixed both.
Result 2: check ALL PASS, 134 checks 0 failed. Now first twin run. Expect build, native tests, parser/detector checks; watch Pd/AMP timing and audit behavior.
Twin run 1: 25/28; everything passed except pd-accuracy: S5 Pd 329 um vs ground 197 um. Host tests passed but my noise probe showed 1-2 mg white noise gives ~100-240 um of double-integrated displacement! I had underestimated the 9806.65 scale. Raised the Pd high-pass to a 10th-order Butterworth at 0.75 Hz (was two 0.707 sections), then saw 1 Hz attenuation margin is tight; now set corner at 1.0 Hz (allowed 0.7..1.0) to cut noise further. Native check passes; rerunning twin.
Feeling: confidence 3/5, frustration 3/5; DSP noise is the real boss here.
Result: twin run 2 PASSED, 28/28. Pd ratios: S1 285/248, S2 290/335, S4 80/61, S5 214/277, S6 145/134 um, all inside factor 1.5 but S5 is 0.77x (1 Hz attenuation at corner 1.0 Hz) and S4 1.31x (noise). Picks/detector still pass all traces. Audit not run.
Feeling: relief 4/5, still slightly nervous about a low-frequency draw pushing Pd under 0.667x. Would like one more twin run and a 1 Hz check.
BLOCK DONE

