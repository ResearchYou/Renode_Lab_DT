# Journal of Sofia Martins

## Block 1, start (min 0)

I read `problem.md`, `renode/README.md`, and all of `firmware/src` and `include`. I will write down what I understand before touching code.

Undefined / unclear wording I noted while reading:
- "PMU" is expanded at the top (phasor measurement unit), okay.
- "PTP (IEEE 1588)" is only named, not explained; the glossary repeats "Precision Time Protocol" but the protocol itself is defined only by sections 2-3 here.
- "ppb"/"ppm" are defined in the glossary, good.
- "400 kV" is not explained (I know it is a high-voltage line).
- "USART2" is not explained in the problem; `renode/README.md` says it is the debug log.
- "correctionField" units are 1/65536 ns; the worked example says 6,553,600,000 is 100 us. Let me check: 6,553,600,000 / 65,536 = 100,000 ns = 100 us. Good. I must divide before subtracting, with truncation toward zero.
- Section 2 says cable takes equally long both directions, and the glossary says at level 1 asymmetry is 0. So the sign formula is offset = (ms - sm) / 2 - asymmetry, and asymmetry = 0 here.
- "the first offset can be a whole second: remove it with one step. After that, change only the rate." So at most one step at the beginning.

Math I will use:
- ms = (t2 - t1) - corr(Sync) - corr(Follow_Up)
- sm = (t4 - t3) - corr(Delay_Resp)
- Since ms = delay + offset and sm = delay - offset (symmetric cable), ms - sm = 2*offset, so offset = (ms - sm)/2. Check sign: if my clock is ahead of master (positive offset), my t2 is larger, so ms is larger; sm is smaller; ms - sm positive -> positive offset. Good.
- Host sample: t1=1,000,000; t2=1,012,500; corr Sync=3000, corr Follow_Up=1000 -> ms = 1,012,500 - 1,000,000 - 3,000 - 1,000 = 8,500. t3=2,000,500; t4=2,010,000; corr Delay_Resp=2000 -> sm = 2,010,000 - 2,000,500 - 2,000 = 7,500. offset = (8500 - 7500)/2 = 500 ns. Matches the comment in test_samples.c.

Doing now: implement `ptp_parse` and `ptp_build_delay_req` in `firmware/src/ptp_msg.c` first, as section 7 advises. I will write a small big-endian reader.

Feeling: confidence 2/5 on the PTP byte layout (first time I see it), 3/5 on the offset math.
Next: compile/run the sample tests if available.

## Block 1, before run 1 (~min 37)

I wrote `ptp_parse` and `ptp_build_delay_req` in `ptp_msg.c`: big-endian readers, version low nibble 2, length field must equal bytes received, type-dependent minimum length, signed correction divided by 65536, time = seconds*1e9 + ns, requester only for Delay_Resp, Announce fields at the stated offsets. Delay_Req gets type 0x1, version 2, length 54, own identity as source, sequence id big-endian, master identity at byte 44.

I tried `check` but this lab says "This lab has no quick check; use run-twin." So I am running the twin even though `exchange.c`, `servo.c`, and `quality.c` are still empty. I expect the build and parse/tests of `ptp_msg` to be reached, and then the host tests for the exchange to fail because `exchange_*` are still TODO.

Feeling: 3/5, slightly nervous about wasting a run on an incomplete implementation.

## Block 1, after run 1 (~min 37)

Result: build PASS, trusted-inputs PASS. Host suite 37/56. I read `output/host_tests.log`: all 12 parse cases and `build-delay-req` PASS, so my byte order and validation are right. The failures are the not-yet-written functions: exchange (6 cases), offset-ahead/behind (2), servo (10), quality (2, aside from the one that passes because UNSYNC is expected before enough samples). That is 20 failures and 56-20 = 36... report says 37, so one of the 56 is something I did not count; fine.

I also noticed the host test expects a first-offset step with `step=1`, `step_ns=-offset` (it printed -833247213), and after 40 offsets of one sign with a zero offset it expects the learned rate to have |rate| > 400 ppb. Good to know for the servo.

Typing: I originally wrote 75 lines, was 15 over the 60-line allowance, so I compressed the big-endian helper functions and switch cases down to 55 lines. `typing-left` then said this block costs 36.7 minutes. I need to write more compactly per block from now on, and I should plan the code on paper before typing.

Feeling: confidence 3/5, relief that ptp_msg passed, frustration 2/5 about the typing pace eating my time budget.
Next block: implement `exchange.c` carefully from section 4 and the sample test; then the offset formula.

BLOCK DONE

## Block 2, start (min 37)

Doing: `exchange.c` and the `struct exchange` in `state.h`.

What an exchange must remember (section 4, read line by line):
- Who I am (`own`, 10 bytes) and who my master is (`master`, 10 bytes).
- The last Sync that is not used up: its sequence id, its arrival stamp t2, and its correctionField. A new valid Sync replaces it ("last Sync"). A Follow_Up counts only if it is from the master, domain 0, same sequence id, and the Sync is still unused; after using it, the Sync is used up.
- The last Delay_Req that is not answered: its sequence id and its departure stamp t3. A Delay_Resp counts only if it is from the master, domain 0, same sequence id, request unanswered, and requester is exactly my 10 bytes. Then the request is marked answered.
- One finished sample waiting to be handed out once: ms and sm, with a `sample_ready` flag.
- `exchange_start` forgets all of that and stores the two identities again. This matters for the "answer from before the start" test and because `pmu.c` calls `exchange_start` after a step (stamps from before the step are void).

Equations: `ms = t2 - t1 - corr(Sync) - corr(Follow_Up)`, `sm = t4 - t3 - corr(Delay_Resp)`, `offset = (ms - sm)/2 - gc_cable_asymmetry_ns()`.

Feeling: confidence 3/5. The matching rules are clear now; the part I am least sure of is whether a Delay_Resp for an old request could sneak in after a new Sync, but the tests and section 4 only mention the last request and unanswered, so I will follow the text literally.
Next: write the code compactly, then maybe await the next block to run.

## Block 2, before run 2 (~min 68)

I wrote `state.h` and the five functions of `exchange.c` (46 typed lines, block costs 30.7 minutes). Expect: all exchange, not-mine, and lost-messages host cases now pass, offset-ahead/behind pass, and the only remaining host failures are servo and quality (the simulation still will not run because the host suite fails).

Feeling: confidence 4/5 on exchange, 3/5 on the exact `(int64_t)` casts for the big timestamp arithmetic.

## Block 2, after run 2 (~min 70)

Result: 45/56 host cases pass. All parse, build, exchange, not-mine, lost-messages, offset-ahead and offset-behind cases pass now. Remaining failures are the 9 servo cases and 2 quality cases. Build and trusted-inputs still pass; simulation not run because the host suite fails.

Then in the same block I also wrote `quality.c`: it keeps a counter `good`; a sample with -1000 < offset < 1000 increments it up to 3, any other sample resets it to 0, and the flag is `GC_LOCKED` only when `good >= 3`, otherwise `GC_UNSYNC`. That is 55 typed lines total this block, so it costs 36.7 minutes. I did not run again after changing quality because the block is nearly at its allowance.

Feeling: confidence 3/5 on quality. I chose 3 consecutive small offsets so the first sample stays UNSYNC (the log shows the first-sample test expects not locked) while 40 good offsets become LOCKED. I am not sure yet whether one bad offset should take LOCKED back immediately; it does in my code, which seems honest to me.

Next block: implement the servo (first offset step, then PI controller), run the twin, and see the simulation for the first time.

BLOCK DONE

## Block 3, start (min 73)

Doing: the servo. First I write the controller equations, as usual.

Plant: offset `e` (ns, my clock minus master) obeys `de/dt = R + u`, where `R` is the unknown crystal error in ppb (ns/s) and `u` is my commanded rate in ppb. A sample arrives every `T = 0.125 s` (8 per second), with stamp noise of order 60 ns.

I will use a PI controller:
- `u = -(Kp * e + I)` (so a positive offset, my clock ahead, commands a negative rate: the opposite sign).
- `I` is updated once per sample: `I += Ki_sample * e`.
In continuous time, `dI/dt = Ki * e` with `Ki = Ki_sample * 8`. Then `e` satisfies `e'' + Kp e' + Ki e = 0`, so natural frequency `wn = sqrt(Ki)` and damping `zeta = Kp / (2 wn)`.

I pick `Kp = 4 ppb/ns` and `Ki_sample = 1 ppb/ns per sample`, so `Ki = 8`, `wn = 2.83 rad/s`, `zeta = 0.707`. For a worst-case initial 50 ppm = 50,000 ppb rate error after the step, the peak offset is about `(R/wd) * exp(-zeta*wn*t_peak) * sin(wd*t_peak)` with `wd = 2 rad/s`, `t_peak = 0.393 s`, giving roughly 5.8 us peak, and it should be below 1 us in a few seconds — well before the 15 s check. The integral must learn 50,000 ppb; with `Ki=8`, an offset of 25 ns sustains the 200 ppb/s thermal drift, so thermal tracking should stay far below 1 us. Noise: 60 ns * Kp = 240 ppb of rate jitter, which is small.

First call: step by `-offset_ns` (remove the whole first offset), reset `I=0`, rate 0. I clamp the commanded rate to +-200000 ppb because that is the hardware limit.

Feeling: confidence 4/5 in the maths, 3/5 in whether the discrete 8 Hz loop with noise behaves as nicely as the continuous equation.
Next: write it, run typing-left, then run-twin for the first simulation.

## Block 3, before run 3 (~min 93)

I wrote the servo (18 typed lines this block, costs 20 minutes). Expect: the 11 remaining host cases pass, so the host suite is 56/56 and the simulation runs for the first time. I am mainly watching `acquire`, `accuracy`, `thermal`, `honest-quality`, `no-step`, and `request-rate`; I do not know how the 8 Hz discrete loop and the 60 ns stamp noise will show up.

Feeling: 4/5 on the controller maths, 2/5 on what the simulator report will look like.

## Block 3, after run 3 (~min 93)

Result: everything passed. Host tests 56/56, build and trusted-inputs pass. Simulation: LOCKED on the last node at 1.60 s; largest error 0.063 us in the quiet stretch 15-18 s; 0.096 us during the warm-up 18-28 s; 0.072 us in the foreign-message stretches; largest error while LOCKED 0.180 us; LOCKED 100.0 % of the time from 15 s to the end; no jump after the first LOCKED and largest rate error 1.19 ppm; 6 to 8 Delay_Req per second. Verdict pass, 22/22 points, 9/9 task checks.

So the PI gains Kp=4 ppb/ns, Ki_sample=1 ppb/ns per sample were conservative enough. The integral learned the crystal error and tracked the 2 ppm warm-up; the rate error of 1.19 ppm is well inside the 50 ppm limit. I never needed a hint, which surprises me a little; taking the time to copy the equations and section 4 rules line by line was worth more.

Feeling: confidence 5/5, relief 5/5, a little proud that the first simulation run was the passing one. I did find the wording "its source is, in all 10 bytes, your master" and "that Sync is not used up yet" hard at first, and "USART2" was only explained in the hardware README. But the maths link is now clear to me: the correctionField truncation and the (ms - sm)/2 formula are the whole game.

Next: write feedback.json when the harness gives me its schema.

BLOCK DONE

