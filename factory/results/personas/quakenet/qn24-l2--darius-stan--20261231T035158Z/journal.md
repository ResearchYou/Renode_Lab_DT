# Journal of Darius Stan

## Block 1 (~min 0-20)
Doing: read problem.md quickly (mostly the task list and the checks table), looked at firmware/src/main.c and quakenet.c and the level2 header/tests.
Expect: level 1 works already, so the work is parser + longer detector confirmation + peak/Pd/AMP.
Result: tried to copy the level2 files and patch everything at once, but the block typing limit refused it; I trimmed back to the starter to stay inside the 40-line allowance. Nothing committed this block.
Feeling: confidence 2/5, frustration 2/5. The hardware part is scary but the parser in Python-brain looks like a sliding window problem, easy.
Next: copy the level2 files in small pieces, starting with the header and Makefile, then parser.
BLOCK DONE

## Block 2 (~min 20-52)
Doing: made a compact level2 header, tiny test shim and Makefile; changed the detector confirmation to 140 samples (1.4 s, between the 0.5 s burst and 1.86 s P) and saved recent |z| for the peak.
Expect: detector no longer fires on 0.5 s bursts; parser functions still missing so host suite won't link yet.
Result: no run yet, budget limit reached.
Feeling: confidence 3/5, frustration 3/5. The 140 number was a guess from the statement; the test comment says 1.86 s so 1.4 s should filter bursts.
Next: write qn_rx_init/qn_rx_feed as a 14-byte sliding window over the beacon.
BLOCK DONE

## Block 3 (~min 52-90)
Doing: wrote qn_rx_init/qn_rx_feed keeping the last 14 bytes and timestamps; on each byte check whether the last 14 bytes decode as a valid n7 beacon (type 0x01, src 0, 7-byte payload, good CRC). Also wrote qn_pick_peak from the saved |z| ring.
Expect: any intact beacon reported on byte 14 with its own first-byte time, junk or cut frames before it ignored; peak gives max |z|*10 in 0.1 mg.
Result: no check yet, qn_pd still undefined so it would fail link.
Feeling: confidence 3/5, frustration 3/5. This "remember last 14 bytes" trick is way simpler than the state machine in the starter.
Next: qn_pd_init/qn_pd_step/qn_pd_um.
BLOCK DONE

## Block 4 (~min 90-124)
Doing: wrote qn_pd with two 0.8 Hz high-passes then two plain integrations (mg -> um/s2 by *9806.65), storing displacement history; started wiring main.c (pd state, qn_rx, AMP state).
Expect: displacement test within factor 1.5; host tests link now.
Result: check twice failed before compiling: my test_level2.c shim includes the problem test by a relative/absolute path that isn't visible to the check sandbox. Not a code error yet, but annoying.
Feeling: confidence 3/5, frustration 4/5. Spending my whole typing budget on copies and the check sandbox cannot even see the problem file is dumb.
Next: finish main.c parser/PICK peak/AMP, then run-twin.
BLOCK DONE

## Block 5 (~min 124-147)
Doing: swapped rx_byte to qn_rx_feed, compute peak at PICK, run qn_pd_step on every sample, queue AMP when pick+300 samples is done, send AMP in serve_slot after PICK.
Expect: build passes, parser/peak/Pd/AMP should work; maybe Pd filter tune needed.
Result: run-twin passed everything first try! host suite 95/95, detector bench 8 traces, beacon behind junk understood, S1 resync, peak exact, Pd S1 224/215, S2 143/156, S4 376/359, S5 79/56, S6 192/170. score 28/28, verdict pass. Audit stage not run in everyday run.
Feeling: confidence 5/5, surprise 4/5. Cool sim tho, the sliding window and 140 samples worked.
Next: nothing, it passed.
BLOCK DONE