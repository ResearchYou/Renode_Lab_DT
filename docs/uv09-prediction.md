# uv09 prediction (written before the first image build)

Five firmwares through the level 1 image. `p` pass, `F` fail, `-` not run. 18 points.

| check (weight) | reference | starter, graded | starter, `UV_RUN_ANYWAY=1` | clearance_half (anyway) | bounce_counted | tick_changed |
|---|---|---|---|---|---|---|
| build (1) | p | p | p | p | p | p |
| host-tests (1) | p | F | F | F | p | p |
| trusted-inputs (1) | p | p | p | p | p | p |
| startup-sequence (2) | p | - | F | p | p | F |
| conflict-free (3) | p | - | F | p | p | p |
| phase-order (2) | p | - | F | p | p | F |
| min-green (1) | p | - | F | p | p | p |
| cycle-split (2) | p | - | F | p | p | F |
| pedestrian (3) | p | - | F | F | F | F |
| no-dark (1) | p | - | p | p | p | p |
| run-completes (1) | p | - | p | p | p | F |

No row is void. Seeds 1 and 2 give the same row.

- The brief's "starter: run-completes passes, positive checks fail" cannot hold in a graded run: a
  starter with stubbed pure functions has a red host suite, which ends the evaluation before Renode.
  So the graded starter scores build and trusted-inputs, and the run checks are shown with the
  mutant switch.
- `no-dark` is expected to pass the starter: the head's power-on all-red has an aspect in every
  group (uv07 said so).
- `tick_changed` writes the reload of a 1 kHz tick (167999) at the 2000 Hz build, so every duration
  of the control loop doubles; min-green passes because greens only get longer.

Cost, one seed (`UV_SEED`): wall 135 s (110 to 170). Graded evaluation, two seeds: 225 s (190 to
270). Peak memory 2.1 GiB (1.9 to 2.5). Image build 30 to 150 s; the layers added to the base are
under 300 MB.

Level 1 size after `frame.c` leaves: 150 to 190 typed lines by `pace.py` from the starter; 174
non-blank non-comment lines in the three reference files (less one for `cross_ms`).
