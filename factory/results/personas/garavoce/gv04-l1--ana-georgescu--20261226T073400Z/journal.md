# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md and renode/README.md once, completely. Notes:
- Codec: fills a half of rx every 8 ms, then that half is ours; must write same half of tx and call codec_done(half) within 8 ms. Status read clears bits and IRQ.
- FIR: 63 q15 taps, int16 input; worst-case accumulator sum |h|*32768 = 63958*32768 = 2,095,815,936 fits int32. Output divided by 32768 with rounding, allowed error 1 step.
- Notch: 50 Hz / 20 Hz. Coefficients need high precision; state y needs fractional bits because feedback near DC has gain ~1/(1+b1+a2) ~ 2600, so Q14 state gives ~0.1 sample error after many rounds; Q28 coefficients.
- Engine: ISR reads status (clears IRQ), stores mask, gives k_sem; worker thread processes, writes tx, codec_done. No busy loop (battery/simulation speed).
Realism note for mentors: codec status read-clears means the ISR must capture before waking the thread; hardware has no lost-clock/overrun recovery shown here. 16 MHz no FPU makes the 63-tap FIR (~8k MAC/half) the deadline risk.

Now writing q15, FIR, notch, engine.

## Block 1, run 1 (~min 10)
Doing: finished all five files (q15_sat, FIR with 62-sample history, Q28 notch with Q14 y state, ISR->k_sem->engine_work). Expect native tests and build green; twin filters should pass accuracy/whine/hum/loud if deadline is met.
Result: all 11 checks pass first try, 21/21; host 95/95; delay 256 samples every half; slowest codec_done 5.28 ms; filter error -97.9 dBFS; hum -54.4 dBFS; whine -102.1 dBFS; loud passage -100.3 dBFS.
Feeling: confidence 5/5, frustration 0/5. Clean.
Mentor notes:
- Main traps for students: int32 accumulator width in FIR (fits by only ~50M, people may reach for int64 or overflow it with input scaling); forgetting the 62-sample history across blocks; notch coefficient precision (Q15 coefficients will drift the 20 Hz notch off 50 Hz) and y fractional bits (too few -> idle tail/noise after silence); reading codec status outside ISR loses IRQ; busy loop slows simulation; writing tx after codec_done or wrong half ordering.
- Realism notes: codec status is read-to-clear with no per-half sequence counter or overrun flag; if two interrupts coalesce, both bits are in one status word and must both be serviced within one 8 ms window, which is tight but doable here (5.28 ms on a 16 MHz M4). Gain register is constant at level 1. No lost-clock handling needed at level 1, though the register exists. The 63-tap FIR on M4 at 16 MHz with no FPU is realistic and dominates the deadline; 5.28 ms leaves little margin if the compiler changes or logging is added.
- Spend: one run, zero hints, ~10 minutes of character time.

BLOCK DONE