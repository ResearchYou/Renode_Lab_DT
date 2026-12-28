# Journal of Ana Georgescu

## Block 1 (~min 40)
Doing: read level1 and level2 statements completely once, read all starter files, copied the level2 header and tests, implemented the sliding-window beacon parser, the 140-sample confirmation, the PICK peak history, the two-stage 0.8 Hz high-pass + trapezoidal double integration for Pd, and the AMP queue/send path in main.c.
Expect: host tests should pass once the copied test file is in place; check could not build because my temporary Makefile path to ../../problem/level2 is outside the sandboxed check copy.
Result: no twin run yet. Notes for mentors: copying the 235-line level2 test file through the editor counts ~203 typed lines, which alone exceeds the 160-line hard allowance for one block; I had to leave test_level2.c empty this block and defer its copy. Also unrealistic: none yet, only the starter's old 51-sample detector rule was intentionally stale for level2.
Feeling: confidence 4/5, frustration 2/5 (tooling/allowance, not the DSP).
Next: put test_level2.c in place over the next blocks, run check, fix any failures, then run the twin and inspect AMP/Pd and F7/F8.
BLOCK DONE

## Block 2 (~min 39)
Doing: copied most of the level 2 host suite into firmware/tests/test_level2.c; had to trim the tail (test_displacement and main) to fit the 160-line hard allowance.
Expect: once the tail is pasted next block, check should compile and tell me whether the parser, 140-sample detector, peak and Pd pass.
Result: file not complete yet, no check run. Tooling note: copying a 203-line provided test file through the editor costs two blocks at this allowance; unexpected friction for a lab starter.
Feeling: confidence 4/5, frustration 3/5 (allowance accounting).
Next: finish the test file, run check, then run the twin.
BLOCK DONE

## Block 3, check and run 1 (~min 99)
Doing: finished the test file, restored the provided Makefile, check passed all 134 host checks. Now running the twin on the network with parser, 140-sample confirmation, peak, two-stage 0.8 Hz high-pass Pd and AMP.
Expect: heartbeat/sync/health and picks fine; check F7 resync, F8 knock rejection, peak and Pd/AMP.
Result: PASS, 28/28 checks, 14/14 task checks (audit not run in everyday mode). Detector bench traces=8 picks=6; PICK peak exact on S1-S5; Pd within ~15% (S1 271/260, S2 534/522, S3 143/122, S4 93/84, S5 61/60 um); AMP sent +3.04..3.43 s; F7 resync S1 sent 4 times and stopped on ACK.
Feeling: confidence 5/5, satisfaction 4/5.
Mentor notes: the DSP/scenario is realistic enough (noise amplified by two integrations, corner 0.7-1.0 Hz makes sense; 140-sample confirmation rejects 0.5 s bursts while picking P within tolerance). The lab friction is tooling: copying the provided level2 test file through the editor counts ~203 typed lines and does not fit the 160-line hard block allowance; and `check` cannot see files outside firmware in its sandbox, so a Makefile referencing ../../problem fails. Also the 45 s run takes ~2.7 min wall, fine. For students the main traps will be: parser resync on arbitrary junk (sliding window, not current partial state), confirmation length, gravity subtraction / high-pass corner and double-integration gain, and sending AMP only after 300 samples while keeping the PICK first.
Next: session complete.
BLOCK DONE

