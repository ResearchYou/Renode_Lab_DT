# uv16: prediction, written before any patch exists

One `*_on_target` mutant per level: a fault of an existing host-killed mutant under `#ifdef __arm__`, the right code in
`#else`. No image is built; the rows fly on `uv15-l1..l3` at seeds 1 and 2.

| level | sibling | file, function | run checks that fail at both seeds | at some seed only | `host-tests` |
|---|---|---|---|---|---|
| 1 | `ped_green_during_main` | `src/seq.c`, `seq_aspects` | `conflict-free` | none | passes |
| 2 | `bad_crc_accepted` | `src/frame.c`, `frame_parse` | `phase-order`, `min-green`, `cycle-split`, `pedestrian`, `no-dark`, `bus-filter` | `slew-limit`, `green-wave`, `holdover-silence` (seed 1) | passes |
| 3 | `plan_offsets_rotated` | `src/frame.c`, `plan_decode` | `corridor-offset`, `slew-limit`, `green-wave`, `holdover-silence`, `plan-change` | none | passes |

The image compiles the `__arm__` branch, so the failed run checks are the sibling's of the uv15 matrix, seed by seed.
