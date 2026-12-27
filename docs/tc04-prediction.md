# tc04 prediction (written before any pod)

Seen before writing: tc02's and tc03's reports, and the host model run on level 1 seeds 1..20 (all pass;
worst early 227 us, idle 92 us, release 0 grid to first step 9 us, completion/deadline 0.689, lower steps 0).

Level 1 reference on the twin, worst of seeds 1..20:

| quantity | prediction | limit |
|---|---:|---:|
| early start | 230 us | 400 us |
| idle while due | 110 us | 500 us |
| release 0, grid to first step | 15 us | 500 us |
| completion / deadline | 0.695 | 1.0 |
| lower steps while due | 0 | 1 |

- Step lines stamped one step early (or two at one time): under 0.1 % of step intervals; several seeds have none.
- `parse_log` + `evaluate` on a real 200 000-line log: 0.8 s, so D2 (i) is not needed.
- Level 3's options (`THREAD_RUNTIME_STATS`, `TRACING`, `TRACING_USER`) change no limit's picture: step median
  50 us both ways (max +1 us at most), pre-emption extra +2 us in the median, grid to first step of the highest
  job +1 us, the five worst values of item 6 each within 5 us (ratio within 0.002), lower steps unchanged.
- Typed lines: `sched_pure.c` 40, `sched.c` 45.
