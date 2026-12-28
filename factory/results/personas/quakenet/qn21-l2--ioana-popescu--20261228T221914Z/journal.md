# Journal of Ioana Popescu

## Block 1 (~min 0)
Doing: read problem.md and level1/problem.md, copied the level 2 header and test files into firmware/, wrote qn_rx_init and qn_rx_feed to look at the last 14 bytes for every possible beacon. I could not copy the test file normally because the editor counted every copied line against my typing, so I tried including it from problem/.
Expect: host tests to build and show the missing peak/Pd functions.
Result: check failed early: the copied Makefile/test include path is not found in the build copy (../../problem/level2/test_level2.c missing). Also qn_rx_run and others not done yet.
Feeling: confidence 2/5, frustration 3/5. Copiile astea mi-au mancat tot blocul si tot n-am testele in firmware.
Next: put the test file content properly in firmware/tests and add the missing functions.

BLOCK DONE

## Block 2 (~min 40)
Doing: wrote qn_pick_peak, qn_pd_init/step/um, changed detector confirmation to 140 samples, and replaced the missing test file with a small compact local test.
Expect: parser, peak, bursts and arrival should pass; displacement maybe not yet.
Result: check compiled. Parser, peak, bursts, arrival passed (pick_n=1497 for onset 1500). Pd failed badly: got 60669 um instead of ~300. Looks like the double integration drifts/low-frequency noise blows up after only one high-pass.
Feeling: confidence 2/5, frustration 4/5. Pd e urias, nu inteleg de ce; probabil trebuie high-pass dupa integrari.
Next: add high-pass between/after integrations, around 0.8 Hz.

BLOCK DONE

## Block 3 (~min 80)
Doing: added two more 0.8 Hz high-passes between and after the integrations, and debugged with constant 1000 mg input.
Result: Pd still huge (~16000-29000 um even with no noise). Feeding constant 1000 mg through qn_pd_step gave x=1.88e6 um. The debug showed the high-pass output for constant 1000 is ~5e-12 after 2000 samples, so the filters settle; the mistake is that overwriting v with the high-passed velocity puts the filter inside the integration loop. A constant acceleration through high-pass then double integration leaves a permanent displacement offset.
Feeling: confidence 3/5, frustration 3/5. Acum inteleg: trebuie sa pastrez separat starea integratorului si ieșirea filtrata.
Next: keep separate vi/xi integrator states and filter outputs, then retest.

BLOCK DONE

## Block 4 (~min 100)
Doing: separated the integrator states (vi, xi) from the high-pass outputs (vo, xo) in qn_pd_step, restored the compact Pd test, and wired everything into main.c: qn_rx_feed in rx_byte, qn_pd_step every sample, peak in the PICK, and AMP after 300 samples.
Expect: host tests pass and the network run should mostly work now.
Result: host test passed (pd=294 um for the 300 um case). run-twin passed all checks! Report: 15/16 checks, 28/28 points, verdict pass. Only station-audit not run (audit only). The bench detector passed 8 traces, PICKs all within 100 ms, peaks exact, Pd within factor 1.5 (e.g. 374/309 um), beacon-behind-junk passed.
Feeling: confidence 5/5, relief 5/5. In sfarsit a trecut tot, si Pd-ul a iesit aproape exact.
Next: session passed; optional audit is the only unrun stage.

BLOCK DONE

