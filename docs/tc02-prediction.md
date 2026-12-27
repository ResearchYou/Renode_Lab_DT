# tc02 prediction (written before any pod, 27 Dec)

Constants of SPEC section 9 (virtual us unless said). "Bound" is the range outside which I call the
prediction wrong.

| Quantity | Assumed | Predicted (bound) |
|---|---|---|
| `STEP_US` with 800 iterations | 50 | 45 (35..60); `STEP_ITERS` for 50: 870 (650..1100) |
| `SWITCH_US` | 8 | 4 (2..8) |
| `WAKE_US` | 5 | 4 (2..8) |
| `REPORT_US` | 2 | 1 (0..2) |
| `BOOT_US` | 5000 | 200 (50..6000) |
| `CLOCK_PPB` | 10000 | 10000 (5000..15000) |
| `TICK_US` | 500 | 500 (fixed) |
| `k_sleep` inside `cage_step` past its asked end | 0 | 700 (500..1100): timeout rounded up to ticks plus one tick |
| `CMD` to the firmware's first access | one quantum | 2 (0..100) |
| one register access, wall | unmeasured | 20 (5..60) wall us |

Cost of 20 virtual s at the spec's load: wall 40 s with the model logging (25..90), 30 s without
(20..70); Renode peak 850 MiB (700..1200). Log 215 000 lines (150 000..260 000), 4 MB (3..6);
Python parse 2 s (1..6). Two equal runs: byte-identical.

The question (a step that never returns, one round = one step of work plus one register write):

| Mechanism | Works | Rounds past budget (min..max) |
|---|---|---|
| A tick-charging supervisor, abort and create again | yes, from a thread and from the timer ISR; create only from a thread | -10..+10: sampling can charge a whole tick for part of one, or miss one |
| B runtime statistics at each tick | yes | 0..11: never early, up to one tick late |
| C one-shot timer corrected at context switches (tracing hooks) | yes, but needs `CONFIG_TRACING_USER` | 0..21: a tick of rounding at each re-arm |
