# Journal of Ana Georgescu

## Block 1 (~min 5)
Read problem.md once, then the four stub modules, main.c, headers, planner/record/fault.
Realism notes for the other mentors: the CAN model has no bit time and the radio FIFO is 3
frames, which trainers should explain; also main.c has no 0x200 keepalive issue because
bench_switches does it. The main-seat timing looks plausible for a CubeSat exercise.

Implemented ccsds_build/parse, tc_check (length 20 + header length 13, APID, HMAC first 8,
window last+1..last+64 with u32 wrap, opcode, SET_MODE state; authentic fresh commands spend
the counter even on codes 5/6), modes_step (SAFE trip soc<80 on EPS, leave SAFE only on
leave_safe, 10 calm / 3 fast on rate reports), modes_switches and hk_fill.

Expect: build and host suite green, bench checks mostly green; possible risk is my
interpretation of the tiny 10-byte tc case leaving out untouched (I do not zero out when n<12).
Next: run-twin.

## Block 1, run 1 (~min 38)
Result: all 24/24 points, 11/11 checks PASS on the first run (seed 1296099906). Host suite
66/66; bench: HK jitter worst 19 ms, HK truth aging 72/300 ms, ACK delay 67/250 ms,
SAFE trip 12/400 ms, leave SAFE 12/500 ms, mode switching 12/500 ms, bus clean (500 ms
keepalive, 15 frames/s max).
Notes for mentors: the task is fair and well specified; the tiny-tc output-touch rule and
the order-of-checks rule are the two things students will get wrong. Realism: on real
hardware a CAN bit time and a 3-frame radio FIFO would need pacing (main.c control path is
fine here); the bench models a 110x orbit and reports perfectly, which is idealised but fine
for level 1.
Feeling: confidence 5/5, frustration 1/5.
BLOCK DONE

