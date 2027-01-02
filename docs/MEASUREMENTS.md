# Measurements

The numbers below, except the gt29 section at the end, are from images up to gt20 and its blank-flash stimulus. The used
journals (`FIELD_HISTORY=1`), the inspection of the ARM object and the separate suite
judge have not been measured in an image yet.

All run ids below exist under `~/lab-runs/` (`gt16/` holds gt16-ref and
gt16-starter; `as-gt/` holds the as-gt-* runs). `wall_seconds` includes
cluster queue wait; `cmd_seconds` is the container command time recorded in
each run's `metrics.json`.

The fresh runs (gt16-ref, gt16-starter) used image `renode-lab/ghosttag:gt15`
with `TAG_COUNT=6`, `SIMULATION_SECONDS=8`, `SECTOR_INDEX=0`, 4 CPU and 4 GiB
(gt16-ref, gt16-starter).

## Fresh end-to-end runs

| Measurement | Reference (gt16-ref) | Starter (gt16-starter) |
|---|---|---|
| Exit code | 0 (gt16-ref) | 1 (gt16-starter) |
| Run wall time, `metrics.json wall_seconds` | 137.36 s (gt16-ref) | 102.29 s (gt16-starter) |
| Container command time, `metrics.json cmd_seconds` | 132.579 s (gt16-ref) | 96.245 s (gt16-starter) |
| Virtual time, `--env SIMULATION_SECONDS` | 8 s (gt16-ref) | 8 s (gt16-starter) |
| Renode real-time factor, virtual / `wall_seconds` | 0.058 (gt16-ref) | 0.078 (gt16-starter) |
| Renode real-time factor, virtual / `cmd_seconds` | 0.060 (gt16-ref) | 0.083 (gt16-starter) |
| Peak memory, `memory_peak_bytes` | 1615.38 MiB (gt16-ref) | 1470.57 MiB (gt16-starter) |
| CPU time, `cpu_usec` | 431.544 s (gt16-ref) | 306.042 s (gt16-starter) |
| Quota wait, `quota_wait_seconds` | 0.0 s (gt16-ref) | 0.0 s (gt16-starter) |
| Exit line | `GHOST_VALIDATION passed=1 sector=0 tags=6/6 rotated=6/6 valid=530 rogues=56 replays=29 recovered=1 energy=35/80` (gt16-ref) | `GHOST_VALIDATION passed=0 sector=0 tags=0/6 rotated=0/6 valid=0 rogues=31 replays=0 recovered=0 energy=none/80` (gt16-starter) |

The real-time factor is computed as the 8 s virtual run (gt16-ref,
gt16-starter) from `--env SIMULATION_SECONDS=8` divided by the run's wall time
(gt16-ref, gt16-starter). `cmd_seconds` includes the native protocol suite,
both Zephyr builds, Renode, and validation, so the command-time ratio is a
lower bound on the Renode-only real-time factor (gt16-ref, gt16-starter).

## Build time (ARM firmware build-only runs)

These earlier runs (as-gt-arm-reference, as-gt-arm-starter) built the Zephyr
tag firmware for `nrf52840dk/nrf52840` with `west build -p always`
(as-gt-arm-reference, as-gt-arm-starter); they did not run Renode.

| Measurement | Reference (as-gt-arm-reference) | Starter (as-gt-arm-starter) |
|---|---|---|
| `cmd_seconds` for ARM tag build | 23.059 s (as-gt-arm-reference) | 28.596 s (as-gt-arm-starter) |
| `wall_seconds` for ARM tag build run | 29.08 s (as-gt-arm-reference) | 34.23 s (as-gt-arm-starter) |
| Peak memory, `memory_peak_bytes` | 729.56 MiB (as-gt-arm-reference) | 747.05 MiB (as-gt-arm-starter) |
| CPU time, `cpu_usec` | 65.497 s (as-gt-arm-reference) | 93.252 s (as-gt-arm-starter) |

## Not measured

- Container image size: not measured (gt16-ref, gt16-starter used the existing
  `renode-lab/ghosttag:gt15` image and ran no image build; gt16-ref, gt16-starter).
- Image build time: not measured (gt16-ref, gt16-starter reused the existing
  image).
- Separate build-phase time inside a full end-to-end run: not measured
  (gt16-ref, gt16-starter); only the whole `cmd_seconds` is in `metrics.json`.
- Renode-only wall time separate from the container command: not measured
  (gt16-ref, gt16-starter); `metrics.json` has only whole-command and full-job
  times.

## gt29: the run at a 100 us quantum (2 January 2027)

Pods of one processor, 2 GiB, image of `gt28` with this change's scripts laid over it. Sector 0,
6 tags, 8 s. Runs under `~/lab-runs/gt29/`; they are not graded evidence.

| Row | Level | Processor seconds | Seconds of the whole Run | Result |
|---|---|---|---|---|
| reference | 1 (gt29b) | 35.3 | 82 | pass |
| reference | 2 (gt29d) | 38.2 | 85 | pass |
| reference, twice | 3 (gt29a) | 36.2, 36.2 | 83, 83 | pass, same logs |
| `arch_ram_epoch` | 2, 3 (gt29d, gt29a) | 38.2, 38.0 | 86, 86 | pass |
| `does_nothing` | 1, 2, 3 | 32.2, 33.8, 32.7 | 78 to 82 | the checks in EXPECTED |

The largest share of a participant processor at any pace mark was 0.83 % (reference and
`arch_ram_epoch`), against a limit of 60 %. Level 3 at sectors 0 to 12 (gtq3, no pace marks): 13
of 13 pass in 30 to 36 processor seconds, 37 epochs each, `valid=` within 7 of about 170.

The quantum at sector 0, level 3, against 10 us: gateway clocks move by about 1 ms, gateway 0
counts 167 valid packets for 168, 58 refused clones for 61 and 27 replays for 26; no epoch more or
less. The pace marks also move packets: the run in 9 slices differs from the same run in two
(gt29c `noslice`, byte for byte gtq2 `w100`) by about one packet a gateway, in all whole quanta.
The tag's log and the journal counts (0, 40, 40, 4176) are those of `gt28` at every quantum.

Builds inside a Run: the gateway's firmware took 44 to 49 s (gt29a to gt29d) and is now built with
the image; the participant's host suite, tag build and the comparison of the trusted files take
44 s together, Renode and the validator 37 s.

### The images `gt29-l1` to `-l3` (built from `c915b40f`)

Matrix `~/lab-runs/gt29mx` (240 rows) and the reference at four more sectors a level,
`~/lab-runs/gt29s` (12 rows). Every row came as the two EXPECTED files say: 13, 51 and 51 other
programs a level in 26, 101 and 101 runs, of which `arch_ram_epoch` (levels 2 and 3) is a right one
and passes at both sectors. None void.

| Level | Accepted runs | Processor seconds, least to most | Dearest | A whole Run of the reference |
|---|---|---|---|---|
| 1 | 7 | 34.5 to 38.8 | reference, sector 0 | 83 to 129 s |
| 2 | 9 | 30.8 to 44.5 | reference, sector 1 | 91 to 138 s |
| 3 | 9 | 32.3 to 43.6 | reference, sector 2 | 86 to 141 s |

The long ones of the last column shared their nodes with two other pods (`gt29s`). `never_sleeps`,
`arch_polls_timer` and `loop_late` used the whole budget and fail at every sector; `reset_loop_late`
ends on its own and fails by its records.
