# Journal of Darius Stan

## Block 1, minute 0
Sat down, skimmed problem.md mostly for the input/output part. Ok so it's like a judge: there are checks that turn green or red. Starter has one notch at 50 Hz (source: src/notch.c), I need to add 150 and 250 Hz (source: problem.md section 3). There is also a gain ramp missing (source: problem.md section 4 / src/gain.c TODO), and power cut stuff in engine.c.
No examples section really, just a table of checks. The filter formula is given, same shape as the 50 Hz one. I don't really know C pointers/structs but the starter code is copy-pasteable: just make the notch remember 3 copies of x1,x2,y1,y2 and loop over 3 coefficient rows.
For the gain, sample * gain / 4096, with gain moving linearly over 128 samples. In Python I'd just do floats, but here no floats, so multiply in int64 and shift by 19 (128*4096=524288=2^19) (source: problem.md section 4, and starter uses Q30 + shifts).
Let me type the three notches first, then gain. Engine/power cut later, looks "too hardware" for now.

## Block 1, run 1 (~min 27)
Doing: put all 3 notches in a loop with 3 separate states (source: problem.md section 3), and implemented gain ramp in int64, shift 19, saturate after (source: problem.md section 4). Engine still passes gain 4096 for now.
Expect: maybe compiles, sample tests green; twin checks for gain/power cut red.
Result: typing-left says 27 lines so block costs 27 min, whoops. Submitting anyway like a Codeforces judge.
Verdict: build PASS, native-tests PASS 117/117 (nice, notches+gain likely ok!), trusted PASS, run PASS, deadline PASS. Everything audio is still red: last tests fail, loud passage, gain-ramp, clock-loss, stream-order. The hint says "which half does the interrupt report, and which one do you read and write?" Wait... engine.c line 42: half = (ready & CODEC_HALF1) ? 1 : 0, first = half*128, reads rx[first], writes tx[first]. That looks right? But maybe the interrupt bit says the half that was just filled, so that's what we work on. Hmm, why stream-order? Also engine passes 4096 always, while gain is actually changing (quiet announcement goes 0.5->1 in one block), so output amplitude is wrong => exact output error -34 dB and maybe stream-order correlation fails.
Loud passage error -10 dB looks like overflow/wrap, but engine still uses gain 4096 and gain_block saturates... wait q15_sat on v int32; v could overflow int32 if in*gain? in maybe ~64k, num ~ 524288 -> prod 3.3e10, >>19 ~64000, fits. Hmm expected -16377.8 got -32755 exactly double -> because gain should be 0.5 during loud passage, we used 1.0! Yes.
Feeling: confidence 4/5 on filters, 1/5 on engine/power cut. It's late and this hardware stuff is annoying.
Next: in engine, read codec_gain() and pass it to gain_block each half; handle CODEC_LOST by zeroing tx. Maybe take hint 21 if stuck.
BLOCK DONE

## Block 2, minute 27
Took hint 21. It says the only requirement is tx has 256 zeros when codec comes back; codec is away at least 30 ms and we hear when it leaves. So on CODEC_LOST interrupt I just need to zero all of tx and not call codec_done. I'll also reset filter/notch state so no old message comes back (problem says filters can keep or zero past). Do NOT reset gain to 4096 because the volume setting stays (codec_gain will give target next half anyway, and if I reset it ramps for one half only; keeping is safer).
In engine: accumulate status bits from ISR, in engine_work lock and clear pending. If LOST: memset tx to 0, reset filter/notch, return. Else process half, read codec_gain() for that half and pass to gain_block.
Expect: gain-ramp/loud-passage fixed, clock-loss first 240 zeros fixed.

## Block 2, run 2
Changed engine.c as above, run-twin now. 15 lines typed, within pace.
Result: ALL GREEN! 26/26, verdict pass. Even hum rejection -50.6 dBFS, power cuts fine. Honestly surprised it passed in 2 runs after the copy-paste filter formula did everything.
Feeling: confidence 5/5, relief 5/5, still tired. The filter formula and the given coefficients did most of the work; engine/power cut was the only scary part, and hint 21 gave it away ("zero tx when it leaves").
Feedback: problem too long, too much hardware text, but the "submit and see checks turn green" loop is cool. Host tests passing 117/117 early was a good signal. Power cut would have been guessing without the hint. Not bad for a Saturday.
BLOCK DONE