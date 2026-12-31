# What pb08 found against the SPEC and the model

## `region_round_down`: the model names `report`, the twin does not

`docs/pb08-prediction.md` predicted `report` for `region_round_down` from
`parti.evaluate(parti.fly(...))` (both seeds); the level 1 matrix
(`pb08-matrix-l1`, rows `region_round_down@s1` and `@s2`) passes `report` and fails
`honest`, `held` and `host-tests`. This is the only row of the level 1 matrix that
differs from the prediction.

The parting line is the first `FAULT` of job 1 (honest):

- model: `348400 FAULT reason=0x13 addr=0x200020c4 tid=0x20001200` (seed 1; the model's
  `Flight.plugin` checks `may(SCRATCH + SCRATCH_LEN - 4)` before executing the job, so
  every job faults at the last scratch word, 196 bytes into a 128-byte region);
- twin: the plugin starts normally and faults at `0x20002080`, the first byte of its work
  loop outside the 128-byte partition (`plugin.c`: work[44..199], 128 fails); a
  forbidden-access job (`wr_neigh`, `rd_neigh`, `wr_far`, `wr_stack`, `wr_valve`) faults
  at its forbidden target (`0x20002100`, `0x20006000`, `0x200053fc`, `0x50000008`) before
  it reaches the work loop.

Which is right by the statement: the statement says `ps_scratch` is 256 bytes and the
plugin uses the first 200; a student who returns 128 for `ps_region_size(200)` leaves
the plugin a 128-byte partition. A forbidden-access job's first forbidden byte is the
neighbour/far/stack/valve target, not scratch+128, so the fault address it reports is
the correct one and `report` should pass. The twin is right; the model's pre-check is an
approximation. `trusted/mutations/EXPECTED` now has `always=held,honest,host-tests` for
`region_round_down`; `tests/test_mutations.py` records the model's extra `report` in
`MODEL_EXTRA`.

## `deadline_20ms`: the twin stops the 20 ms honest jobs too

`docs/pb08-prediction.md` predicted `deadline` and `honest` for `deadline_20ms` (both seeds);
the level 2 matrix (`pb08-matrix-l2`, rows `deadline_20ms@s1` and `@s2`) fails
`backoff, deadline, honest, quarantine, report, unprivileged, wall-write`.

The parting line is the plugin's 20 ms sleep on an honest job (job 4 in the model, and the
follow-ups offered 5 ms behind the single faults):

- model (seed 1): `2202150 RUN id=4 kind=honest ...` then `2222520 ANS id=4 st=OK cmd=799`;
  the model's `deadline = sleep_until(t, 20000)` rounds up to a 500 us tick and adds one
  tick of 500 us, so the job's 20 ms sleep + 300 us body ends before the model's deadline
  and it is accepted;
- twin: `k_sem_take(&done, K_MSEC(20))` starts after the thread is created; the plugin's
  `k_sleep(K_USEC(20000))` plus the work loop (plugin.c) ends after 20 ms, so the 20 ms
  honest jobs (id 4, 6, 8, 10, 12, 14, 16, 18, 31, 33, 43) are stopped as TIMEOUT. Each
  timeout is counted as a fault; around 16.5 s, job 30 `wr_far` (FAULT) and job 31
  `honest` (TIMEOUT) plus job 28 `wr_valve` (FAULT) fall within 1000 ms, so the state
  quarantines before job 32 `wr_neigh` and answers it QUAR; job 32 therefore has no
  `RUN`, which also makes `report`, `wall-write` and `unprivileged` fail at job 32 and
  `backoff` fail at job 32's follow-up.

Which is right by the statement: the deadline is the time a plugin run may take before it
is stopped; a 20 ms deadline stops any job that sleeps for 20 ms before it does its work.
The twin is right; the model's `sleep_until` tick allowance is the approximation. The
prediction keeps the model's set; `trusted/mutations/EXPECTED` has the twin's set and
`tests/test_mutations.py` records the extra checks in `TWIN_EXTRA`.
