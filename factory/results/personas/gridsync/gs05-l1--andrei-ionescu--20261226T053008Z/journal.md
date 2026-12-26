# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 0)
Read the starter code first, then problem.md. I know PTP timing math and PI loops from CAN/STM32 work; Zephyr is new to me. Wrote all five files in one go:
- ptp_msg.c: big-endian parser with strict length/version checks, Delay_Req builder (source=own, target=master at byte 44).
- exchange.c: state machine tracking pending Sync seq/t2, matching Follow_Up, one outstanding Delay_Req seq/t3, Delay_Resp with requester check; computes ms/sm and offset=(ms-sm)/2 - asym.
- state.h: per-module state structs.
- servo.c: first sample steps by -offset, then PI with Kp=2, Ki=2 (dt=0.125s) clamped to +/-200000 ppb.
- quality.c: LOCKED after 3 samples under 200 ns; drop to UNSYNC above 500 ns.
Expect: build OK, native tests pass, samples count up ~8/s, locks within a couple seconds. Annoyed I burned 134 typed lines because of the line counter — this pace thing is stricter than a real IDE.
Run 1: build passed, 54/56 host cases passed, but offset-ahead/offset-behind segfaulted (signal 11). The only hardware access in exchange_offset was gc_cable_asymmetry_ns() -> register at 0x50000000, which is unmapped on the host. The problem says the cable is symmetric (6-20 us both ways), so exchange_offset must be pure: (ms-sm)/2. Removed the hardware call.
Expect: 56/56 host cases, then the twin runs.
Next: run-twin again.

## Block 1, after run 1 (~min 5)
Feeling: confidence 4/5, frustration 3/5. Host test harness compiles gridclock.c but has no mapped registers; calling a hardware getter inside a pure function is a trap.

## Block 1, run 2 (~min 8)
Run 2: all 22/22 points, 11/11 checks passed. LOCKED at 5.28 s worst node, error 0.037 us quiet, 0.160 us thermal, 0.260 us max while LOCKED, rate error 0.63 ppm, 6-8 requests/s. Foreign messages handled by the exchange state machine.
Feeling: confidence 5/5, frustration 1/5. Done in two runs, without hints, but the typing-pace accounting charged this block 38.3 minutes for 134 lines, which is a strange way to measure a hackathon. Total time charged ~38+ minutes for a task that took two runs.
Result: PASS 22/22.

BLOCK DONE