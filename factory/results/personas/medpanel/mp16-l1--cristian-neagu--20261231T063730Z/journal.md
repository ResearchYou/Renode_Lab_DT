# Journal of Cristian Neagu

## Block 1, start (~min 0)
Read problem.md once. Five pure functions plus the panel loop. Writing all of it in one go, pattern matches the stub. Expect host-tests green, maybe a red check or two.

## Block 1, check 1 (~min 1)
Doing: filled mp_pure.c (debounce, decode table, alarm thresholds, priority first active) and medpanel.c (5 ms poll, decode on AB change, debounce push via mp_debounce_step, snprintf both rows, rewrite on change).
Result: host suite 21/21 pass.
Feeling: confidence 4/5, fatigue 1/5. Nice.

## Block 1, run 1 (~min 2)
Doing: ran the twin unchanged.
Result: 17/17 all green first shot. encoder, step, status, alarm, priority all pass. Took 14.5 s wall.
Feeling: confidence 5/5, happiness high, that was fast. Pizza time.
Next: nothing, done. BLOCK DONE