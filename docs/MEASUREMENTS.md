# Measurements

The numbers below are from images up to gt20 and its blank-flash stimulus. The used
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