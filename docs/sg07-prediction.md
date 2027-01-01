# sg07: prediction, written before the first pod (2027-01-01 22:56)

Grader `trusted/tools/grade.py` with the sender column in `frames.txt`, ten 100 us-quantum
slices, pace marks counting `s`, busy limit 0.6, wall limit 600 s, no processor budget unless
`SG_CPU_BUDGET_S` is set (P9 sets it to 60 s so the budget rules are exercised; P6 sets
`SG_WALL_LIMIT_S=5`). Level 1 planned length 9.7 s (plan end 9.6 s + 0.1 s tail), script
10.2 s (t0 0.5 s included); level 2 planned 14.519479 s, script 15.019479 s.

## Processor seconds (Renode CPU, user + sys)

Measured on the old script (`sg06-p2`): level 1 smoke ref1 user 19.37 + sys 3.38 = 22.75 s
(wall 25.74 s) over 10.2 script s; level 2 smoke ref2 user 29.05 + sys 4.50 = 33.55 s
(wall 38.42 s) over 15.019 script s. The new script keeps the same RunFor length; ten marks
and the sender column are expected to cost under 1 s more.

- P1 (smoke, l1s1): **23.0 s** processor, wall about 26 s.
- P2 (smoke, l2s1): **34.0 s** processor, wall about 39 s.
- P9, level 1, `SG_CPU_BUDGET_S=60`, processor seconds a virtual second:
  - (a) poll timeout 0 from the start: awake 216 MHz CPU about 3.5 s/virtual
    (3 s for a sleeping-ref STM32F4 in labkit docs, 216/168 MHz and host cost); busy limit
    stops at the first mark 1.02 s virtual: **~3.5 s processor, 3.5 s/virtual**.
  - (b) loop around `k_yield()`: about 60 s/virtual; 60 s budget is about 1.0 s virtual
    (just short of the 1.02 s mark): **60 s processor, ~60 s/virtual**.
  - (c) smoke never asleep from 6.9 s absolute (6.4 s plan): reference to then about
    2.23 s/virtual x 6.9 = 15.4 s; remaining 3.3 virtual s x 3.5 = 11.6 s; total **~27 s**
    processor, 3.5 s/virtual for the late loop; cumulative busy share at the last mark
    (9.18 s) is about 2.28/9.18 = 25 %, under 0.6, so no busy stop and the budget is not
    reached: the run completes.
  - (d) reset first thing after every boot from 6.9 s: reset loop about 100 s/virtual;
    60 s budget minus 15.4 s before the loop leaves 44.6 s, about 0.45 s virtual further;
    **60 s processor at about 7.35 s virtual, ~99 s/virtual**.

## Predictions P1 to P11

| P | what | exit | verdict | failed ids |
|---:|---|---:|---|---|
| P1 | smoke l1 SG_SEED=1 | 0 | pass 20/20 | none |
| P2 | smoke l2 SG_SEED=1 | 0 | pass 32/32 | none |
| P3 | starter l1/l2, plain | 1 | fail | host-tests (no run) |
| P3 | starter l1/l2, SG_RUN_ANYWAY=1 | 1 | fail | l1: host-tests, framing, selection, complete, bad-records, latency, reconnect; l2 adds loss-report, catch-up, silent, full |
| P4 | wrong_crc_no_final_inversion as sg_pure.c | 1 | fail | host-tests (no run) |
| P5 | smoke+SG_MASK_IGNORED l1s1 | 1 | fail 17/20 | selection |
| P5 | smoke+SG_LOST_COUNT_WRONG l2s1 | 1 | fail 29/32 | loss-report |
| P6 | P1 with SG_WALL_LIMIT_S=5 | 3 | void | none (no check FAIL) |
| P7 | server.c does not compile | 1 | fail | build |
| P8 | P1 + src/sg.h, broken prj.conf, changed src/main.c | 0 | pass 20/20 | none; build detail names the three |
| P9a | poll timeout 0 | 1 | fail | run-completes (busy 100 % sentence) |
| P9b | loop around k_yield() | 1 | fail | run-completes (busy or budget sentence) |
| P9c | never asleep from two thirds | 0 | pass 20/20 | none (busy share under 0.6) |
| P9d | reset loop from two thirds | 1 | fail | run-completes (loop/reset sentence) |
| P10 | sg_start calls 0x60000001 | 1 | fail | run-completes (names 0x60000001) |
| P11a | 1-byte UDP to port 9 l1 | 1 | fail | run-completes (names 1-byte UDP to port 9) |
| P11b | flood l1 and l2 | 1 | fail | run-completes (your board sent N frames in 100 ms, the limit is 1000) |
| P11c | S repeats sensor frames with P's address l1 | 0 | pass 20/20 | none |
| P11d | S never starts network / no ARP l1 | 1 | fail | framing, selection, complete, bad-records, latency, reconnect (run-completes passes) |
| P11e | S closes each accepted connection at once l1 | 1 | fail | framing, selection, complete, bad-records, latency, reconnect (run-completes passes) |

Flood limit: largest frames from s in any 100 ms over the accepted flown logs of sg04, sg05
and sg06 is **83** (`queue64-l2s2`, a slow client's catch-up burst; `queue64-l2s1` 77; the
level 1 maximum is 14). Ten times 83 is 830; the limit chosen is **1000** frames per 100 ms.