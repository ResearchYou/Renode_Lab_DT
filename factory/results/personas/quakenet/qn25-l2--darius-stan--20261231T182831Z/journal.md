# Journal of Darius Stan

## Block 1, start (min 0)
Skimmed problem.md and the starter. Level 2 asks for a beacon parser (qn_rx_init/feed), a change in the detector confirmation, peak, Pd and AMP. Starter doesn't even link the host tests because the new functions are missing. Let me run `check` first like a submit and see the verdict.

## Block 1, after check
Doing: wrote the beacon parser as a 14-byte sliding window over the last bytes, and changed the detector confirmation from 50 to 140 samples (so 0.5 s knocks don't pick). Put stubs for peak and Pd so it links.
Result: 135 checks, 9 failed. Parser is all green and the detector tests (bursts, arrivals, long hold) pass! Only peak (got 0) and Pd (got 0) fail, because I stubbed them.
Feeling: confidence 3/5, frustration 2/5. Parser was way easier with the sliding window than a state machine.
Next: fill in qn_pick_peak and qn_pd_*, then wire main.c.

## Block 2, check
Doing: implemented qn_pick_peak (max |z| over 100 samples from pick) and Pd with two 0.8 Hz high-passes then two integrations, scaled to um. Stored displacement in a 512 ring.
Result: 135 checks, 0 failed, ALL PASS.
Feeling: confidence 4/5, relief 5/5. Weird that the filter params worked first try.
Next: wire qn_rx into main.c rx_byte, put peak into PICK, run Pd every sample and send AMP.
## Block 3, run 1 before
Doing: wired qn_rx into rx_byte, put qn_pick_peak into the PICK, fed qn_pd_step every sample, and queue an AMP with the PICK's pick time and Pd once 300 samples from the pick are in; sent in serve_slot after PICK.
Expect: build green, host tests green, some network checks maybe.
Result: ran the twin. Everything green! 28/28, all checks pass: parser behind junk, detector bench, pick, peak, Pd, retransmit, AMP. Pd numbers like 469/465, 136/110 um, all inside factor 1.5.
Feeling: confidence 5/5, very happy. Didn't expect the 0.8 Hz two high-passes + two integrations to work first try. Tired but done.
Next: none, session passed. Writing feedback.
BLOCK DONE