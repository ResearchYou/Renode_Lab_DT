# Mutants of the reference station

Each patch changes one thing in `reference/station` (`patch -p1 -d <copy of reference/station>`).
[EXPECTED](EXPECTED) names the checks that must fail on **every** seed; a mutant that fails
nothing else than its row says is killed. `arm-*` patches change only `#if defined(__arm__)` code:
the host suite passes and the run must catch them.

- Predict without a cluster (needs labkit 1.5: `/opt/labkit` or `LABKIT_DIR`):
  `python3 tests/sim/run_sim.py --patch tests/mutations/<name>.patch --seed 1`, or all of them:
  `python -m pytest tests/sim` (`QN_SIM_SEEDS=1,2,4` for more events).
- Run for real: `python3 -m labkit.matrix prepare` with a setting per `QN_SEED` (1 and 7; level 2: 1 and 2), `lab
  batch`, then `python3 -m labkit.matrix compare --expected tests/mutations/EXPECTED RUNS`.

Level 2: [tests/mutations_l2](../mutations_l2/EXPECTED) patches `reference/station_l2`; add `--level 2` to
`run_sim.py`.

These directories and `redteam/` are not copied into the image.

Changes that no check can see, and why that is right: one sample popped per interrupt instead of a
loop (the FIFO then stays 24 deep, every sample still arrives with its right time); a second
trigger after re-arming (`process_sample()`, which the participant does not write, sends one PICK).
