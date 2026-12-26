# Journal of Sofia Martins

## Block 1, start (min 0)
Read problem.md carefully. Terms I had to check: q15 is a whole number /32768; limit = saturate to int16; dBFS = 20 log10(rms/32768); "half" = 128 samples = 8 ms. "DMA" is defined (direct memory access). "IRQ" is not spelled out in the statement, I know it means interrupt. "CODEC_LOST" is defined in the header and section 4.
Equations written down:
- Notch: y[n] = b0 x[n] + b1 x[n-1] + b0 x[n-2] - b1 y[n-1] - a2 y[n-2]. Three in series (50, 150, 250 Hz). Each needs its own x1,x2,y1,y2.
- Gain: sample i (0..127) multiplied by g + (G-g)(i+1)/128, g old gain, G target. Start g=4096 (1.0). Then limit once. Product needs 64 bits: sample up to ~64000, gain up to 8192, ramp numerator up to 128*8192 ~ 2^20, so product ~2^37.
- Power cut: CODEC_LOST interrupt, tx must be 0 before playback restarts, race with engine_work writing tx.
Plan: first the three notches in notch_state.h/notch.c, then gain, then engine. Do one piece per block to respect typing pace.

## Block 1, run 1 (~min 5)
Doing: replaced the single notch state with 3 sections and a 3-row Q30 coefficient table; cascaded the three notches per sample, shifting back from GUARD bits after each section (sources: problem.md section 3 formula/table, starter notch.c).
Expect: native notch tests (constant and 50/150/250 Hz hum) pass; gain tests still fail because gain_block is untouched.
Result: build PASS, host tests 106/117 right; all 11 failures are gain-ramp/gain-limits, so the three notches passed the host tests. Simulation checks were not run because the host suite failed first.
Feeling: confidence 3/5, frustration 1/5. The notches worked on the first try, which makes me a bit suspicious about hidden overflow on extreme values, but the starter's 64-bit sum with 12 guard bits held.
Next: gain_state.h and gain.c (the ramp, 64-bit product, limit once after gain).
Typing this block: 22 lines.
BLOCK DONE

## Block 2, run 2 (~min 26)
Doing: wrote gain_reset (current=4096) and gain_block with int64 product in[num]/2^19, rounding by adding 2^18, then shifting and limiting once (source: problem.md section 4 formula). State stores the current gain.
Expect: host tests 117/117; simulation runs, gain-ramp still fails because engine.c passes constant 4096.
Result: build PASS, host 117/117 PASS (gain tests fixed). Simulation now ran: block-deadline PASS (slowest 4.24 ms of 8 ms, so the three notches fit), silence PASS. Failing: stream-order, filter-accuracy, whine/hum (quiet speech 2.1 dB too quiet), loud-passage, gain-ramp (-40.2 dBFS), clock-loss (first 240 not zero).
Feeling: confidence 3/5, frustration 2/5. The host tests are green, and the 4.24 ms timing tells me the filter is fast enough. The quiet speech being 2.1 dB too quiet is expected because engine still multiplies by 1.0 while the codec asked for other gains.
Next: engine.c — capture codec_gain() in the ISR with the half, pass it to gain_block, handle CODEC_LOST by zeroing tx and not letting an old computation overwrite it.
Typing this block: 14 lines.
BLOCK DONE

## Block 3, run 3 (~min 45)
Doing: engine.c. ISR reads status; on LOST it zeroes tx, drops pending ready and increments epoch; on HALF0/HALF1 it stores status and codec_gain() together. engine_work takes a snapshot under irq_lock, resets filter/notch/gain once per epoch change (after a power cut), computes FIR and notches outside the lock, then under irq_lock writes gain_block with the saved target and calls codec_done only if no power cut happened during the computation. (source: problem.md section 4 power-cut timing, hint in report "who wrote it last")
Expect: all host tests still pass; simulation stream-order/filter/whine/hum/loud/gain-ramp/clock-loss should improve; especially first 240 samples after power cut are zero and no old computation overwrites tx.
Result: ALL PASS — 26/26 points, 13/13 checks, 11/11 task checks. stream-order delay 256 in every half second; filter error -94.5 dBFS; whine -94.9 dBFS; hum -62.5 dBFS; silence -180 dBFS; loud passage error -98.2 dBFS; 5 new gains error -92.1 dBFS; power cuts first 240 zero and error -95.0 dBFS from 250 ms; slowest half final 4.24 ms.
Feeling: nervous about the race between ISR zeroing tx and engine_work writing tx; I put the final write and codec_done in the same irq_lock section and check the epoch.
Next: run-twin.
Typing this block: 30 lines.
BLOCK DONE

Session outcome: passed on run 3 at minute ~45 of 80. Sofia is relieved; the race reasoning (zero tx in ISR, check epoch under irq_lock before writing tx and calling codec_done, reset filter state once per epoch) worked on the first simulation run with the engine wired.

