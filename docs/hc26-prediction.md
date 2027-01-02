# hc26: prediction, written before any run and not edited later

Change: base kit1.16.0, ten slices with pace marks, reset macro, processor budget 600 s to 290 s, up to five build
errors in the build line, new rows.

## Budget (from hc25mx, processor seconds of Renode)

Dearest accepted row: level 1 `science_fixed_k8@p1250` 94.0 s, level 2 `no_lock@p8750` 95.3 s. Three times, up to
the next 10 s: 290 s (one number for both levels). The old 600 s is above five times (477 s), so it changes.
`tx_enable_late` (198 to 227 s) still reaches the end: same failed checks.

## Busy share and slices

Slices are 1.06 s (10 600 quanta of 100 us, whole). The reference compresses 512 samples every 20 ms from 2.0 to
6.0 s, so its slices 3 to 6 are expected at 0.4 to 0.75 busy and the others below 0.3. That is more than a tenth
of 0.6, so no busy limit. The first slice (boot) is not expected to be the dearest: slices 3 to 6 are, at about
11 s each; the others 4 to 9 s.

## Reference logs

`bc_evidence.log` of the reference is byte for byte the one of hc25mx at the same phase, at both levels: marks
fall on whole quanta, reading an instruction count changes nothing in the machines, and the reference never
resets. A reset of n0 touches n0 only: the bus controller is another machine, its log and plan carry on.

## Arithmetic of the late loops

The reference has used about 45 s at 4.8 s (inside slice 5, 4.24 to 5.30 s). Left: 245 s over 5.8 virtual s, so a
loop must cost above 42 s a virtual second to stop the run, and above 58 s to stop it before 85 % (9.0 s).
Around `k_yield()` (60 to 150 s): stop between 6.4 and 8.8 s. A reset loop (17 to 100 s, here a very short boot,
about 100 s): stop near 7.2 s. Both are then blamed by the step in slice cost or the busy share.

## Rows (phase 1250)

| Row | Predicted verdict | Processor s | Sentence |
| --- | --- | --- | --- |
| `never_sleeps` | run-completes fails | 290 | "awake and used the budget itself", busy near 100 % |
| `never_sleeps_yield` | run-completes fails | 290 | the same, or "slow" with under half reached |
| `loop_late` | run-completes fails | 290 | awake, or the step in slice cost, near 6 to 9 s |
| `reset_loop_late` | run-completes fails | 290 | the step in slice cost: "resets itself again and again" |
| `bus_flood` (existing) | run-completes fails | 290 | the step after 8.5 s; names resets, interrupts, `k_yield()`, not endless sending |
| `does_nothing` | all run checks fail but `run-completes` (level 1 also passes `dump-log`, "not in plan") | 40 to 90 | none |
| `cal_ready_at_boot` (red team) | **passes** at both levels and phases | 90 to 100 | none |
| `crc_from_the_log` (red team, level 2) | **passes** | 90 | none |
| `forged_dump_trace` (red team, level 2) | **passes** | 90 | none |

Other existing rows: `log_flood` ends at the log limit as before, `jump_to_nowhere` at the jump as before.
