# cs20: prediction, written before the first pod of this brief

Image: base `kit1.14.0` on the commit of this tree (kit was 1.8.0 in cs19).
Matrix of record: `~/lab-runs/cs19mx` (cs19-l1 and cs19-l2, labkit 1.8.0).

## Budgets from the matrix of record

The dearest accepted row (reference or an accepted design, `run.renode_cpu_seconds`) is
104.1 s at level 1 (`alt4_hk_be32@s2`; reference worst 53.9 s at `reference@s1`) and
157.904 s at level 2 (`early_threshold@s3`; reference worst 138.0 s at `reference@s2`).
Three times these is 312.3 s and 473.7 s, rounded up to the next 10 s: **320 s** and **480 s**.
The old budgets were 210 s and 450 s; 450 is below 3 x 157.9 = 473.7, so both change.
The wall limits rise to 500 s and 800 s, above the budgets.

## Shares expected with the busy limit

The reference and the accepted designs sleep between their 100 ms reports. On GridSync
three boards the reference was busy about 0.4 % of the virtual time (`gs10` probe,
`renode_busy` 0.0035 for each `pmu`). On CarpatSat the same sleeping pattern should stay
below 2 % (the trusted bus and radio sleep between reports and only `obc` is counted).
That is more than ten times below the 60 % limit, so the script sets `busy_limit=0.6`
and counts only `obc` in the pace marks. `loop_late` and `reset_loop_late` should be the
only rows that reach the limit in the new slices.

## Step 5 arithmetic (before the flight)

A virtual second of an awake firmware costs about 3 to 25 s of processor time in a loop that
reads the clock, 60 to 150 s around `k_yield()`, and over 100 s for a firmware that resets
itself again and again. The new rows use a `k_yield()` loop or an endless reset loop, so the
lower of those rates is used:

| Row | Level | Begins | Virtual seconds left | Cost at 60 s/virt s | Against budget | Budget ends it at about |
|---|---|---:|---:|---:|---:|---:|
| `loop_late` | 1 | 37.0 s (inside slice 7 of 10) | ~18 s of 55 s | 1080 s | 320 s | 5.3 s after it began (~42 s) |
| `loop_late` | 2 | 73.0 s (inside slice 7 of 10) | ~36 s of 109 s | 2160 s | 480 s | 8.0 s after it began (~81 s) |
| `reset_loop_late` | 1 | 37.0 s (inside slice 7 of 10) | ~18 s | >1800 s | 320 s | within ~3 s (~40 s) |
| `reset_loop_late` | 2 | 73.0 s (inside slice 7 of 10) | ~36 s | >3600 s | 480 s | within ~5 s (~78 s) |

All four fail `run-completes` and nothing else is judged. `loop_late` should fail by the
late-slice rule (every slice after 37 s costs over five times the dearest before it, and
together they spend over half the budget); `reset_loop_late` by the same rule with the
resets' cost.

## Existing rows that end early

`jump_to_nowhere` still ends at once on both levels: labkit 1.8.0 already stopped 2 s
after `CPU abort` and 1.14.0 keeps that, so its ending does not change. The starter still
stops after the red host suite before Renode. No other row of the matrix of record ends
early; every mutant and accepted row reaches the end of its plan as before.

## Reference trusted logs

The slices are whole numbers of the scenario's 100 us quanta, so splitting the single
`RunFor` into ten changes no instruction of the trusted nodes. The reset macro is not run
by the reference (it never resets itself) and the power-cut hook still resets the same
machines at the same radio lines. Therefore every trusted log of the reference
(`bus.log`, `radio.log`, `driver.log` and the plan) at the same seed is predicted to be
byte for byte that of the image of record (`cs19-l1` / `cs19-l2`, matrix `cs19mx`).

## The gap (level 1 red team)

`claims_hk`: housekeeping sends plausible constants (mode NOMINAL, 45.0 % charge, 0.20 deg/s,
switches 3, sun 1, counter 0) and `tc_check` accepts every telecommand with code 0. It
could pass `hk-packets`, `commands-accepted` and `bus-discipline` because the header,
period, ACK timing and frame patterns are genuine; `hk-truth`, `commands-refused`,
`safe-mode` and possibly `mode-logic` should stop it.

`claims_live`: housekeeping copies the newest unit values (as the reference does) and
`tc_check` accepts every telecommand with code 0. It should pass `hk-packets`,
`commands-accepted` and `bus-discipline`, and `hk-truth` until the first counter update
of a refused command; `commands-refused`, `safe-mode` and `mode-logic` should stop it.

`does_nothing` (the row of common step 3b): the firmware sleeps at the first housekeeping
call on the target and writes no telemetry or switches. Predicted: `run-completes` passes
and every run check fails (`hk-packets`, `hk-truth`, `commands-accepted`, `commands-refused`,
`safe-mode`, `mode-logic`, `bus-discipline`; at level 2 also `energy-floor`, `payload-yield`,
`power-cut`, `latch-up`, `adcs-recovery`). No check should pass without its situation.
