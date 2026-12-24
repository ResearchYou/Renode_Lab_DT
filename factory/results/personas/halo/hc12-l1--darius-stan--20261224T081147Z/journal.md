# Journal of Darius Stan

## Block 1, run 1 (~min 5)
Doing: skimmed the problem looking for examples/verdict, looked at main.c and a few files. This is C, ok. Submitting the untouched code first to see what the judge says.
Expect: some checks red, the task text said hk-deadline and hk-latency fail first.
Result: 9/11, red only hk-deadline and hk-latency, late starting frame 302 (3.0s CAL) and lots more in science pass.

## Block 1, run 2 (~min 18)
Doing: took hints 2 and 3. Changed info_lock from k_sem to k_mutex (priority inheritance) and moved meteo_calibrate and the snapshot math outside info_lock, publishing all fields under a short lock (source: hint 2/3 + meteo.c). Expect: CAL frames and science pass frames no longer block bus_sched.
Result: baseline fixed, only frame 941 at 9.5s late by 2.0 ms, max 2.0 ms, p99 0.9 ms. That's the TRACE request time. So packing/sending TRACE inside the RX interrupt is stretching one HK.

## Block 1, run 3 (~min 27)
Doing: moved send_trace out of the uplink ISR into a small thread on trace_tick at prio 5, so bus_sched (prio 2) can preempt it. ACK still goes straight out from the ISR.
Expect: frame 941 back under 1 ms, all 11 green.
Result: 101/101, all 11 PASS. max 1.1 ms, p99 0.9 ms. Done in 3 runs and 2 hints. The twin is basically an online judge with a latency chart, pretty cool.
Feeling: confidence 5/5, frustration 1/5.

BLOCK DONE