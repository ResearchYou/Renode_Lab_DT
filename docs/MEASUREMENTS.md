# Measurements

All numbers below are from the four review runs under `~/lab-runs/review/hc04-*`
(`hc04-ref-l1`, `hc04-starter-l1`, `hc04-ref-l2`, `hc04-starter-l2`), whose
`metrics.json` files are copied there with the run logs. Both images were run as the
platform starts them (`/workspace/scripts/entrypoint.sh`) with 4 CPU and 4 GiB
(hc04-ref-l1, hc04-starter-l1, hc04-ref-l2, hc04-starter-l2).
`wall_seconds` includes cluster queue wait; `cmd_seconds` is the container command time
recorded in each run's `metrics.json`.

The run's virtual time is 10.05 s, shown in each run's log line
`wrote /tmp/halo/halo.resc: quantum 0.0001, 00:00:10.050000` (hc04-ref-l1,
hc04-starter-l1, hc04-ref-l2, hc04-starter-l2). The real-time factor is the 10.05 s
virtual run divided by the run's `wall_seconds` or `cmd_seconds` (hc04-ref-l1,
hc04-starter-l1, hc04-ref-l2, hc04-starter-l2).

## Level 1

| Measurement | Reference (hc04-ref-l1) | Starter (hc04-starter-l1) |
|---|---|---|
| Exit code | 0 (hc04-ref-l1) | 1 (hc04-starter-l1) |
| Run wall time, `metrics.json wall_seconds` | 122.73 s (hc04-ref-l1) | 122.68 s (hc04-starter-l1) |
| Container command time, `metrics.json cmd_seconds` | 117.386 s (hc04-ref-l1) | 116.748 s (hc04-starter-l1) |
| Virtual time, `--env` default VIRT_S in `run_eval.sh` and log `halo.resc` | 10.05 s (hc04-ref-l1) | 10.05 s (hc04-starter-l1) |
| Renode real-time factor, virtual / `wall_seconds` | 0.082 (hc04-ref-l1) | 0.082 (hc04-starter-l1) |
| Renode real-time factor, virtual / `cmd_seconds` | 0.086 (hc04-ref-l1) | 0.086 (hc04-starter-l1) |
| Peak memory, `metrics.json memory_peak_bytes` | 1739718656 bytes = 1659.12 MiB = 1.62 GiB (hc04-ref-l1) | 1737527296 bytes = 1657.04 MiB = 1.62 GiB (hc04-starter-l1) |
| CPU time, `metrics.json cpu_usec` | 293.247 s (hc04-ref-l1) | 292.743 s (hc04-starter-l1) |
| Run result line | `LAB_RESULT scenario=halo variant=level1 passed=1 score=101/101 checks=11/11` (hc04-ref-l1) | `LAB_RESULT scenario=halo variant=level1 passed=0 score=66/101 checks=9/11` (hc04-starter-l1) |

## Level 2

| Measurement | Reference (hc04-ref-l2) | Starter (hc04-starter-l2) |
|---|---|---|
| Exit code | 0 (hc04-ref-l2) | 1 (hc04-starter-l2) |
| Run wall time, `metrics.json wall_seconds` | 121.65 s (hc04-ref-l2) | 120.6 s (hc04-starter-l2) |
| Container command time, `metrics.json cmd_seconds` | 117.526 s (hc04-ref-l2) | 114.793 s (hc04-starter-l2) |
| Virtual time, `--env` default VIRT_S in `run_eval.sh` and log `halo.resc` | 10.05 s (hc04-ref-l2) | 10.05 s (hc04-starter-l2) |
| Renode real-time factor, virtual / `wall_seconds` | 0.083 (hc04-ref-l2) | 0.083 (hc04-starter-l2) |
| Renode real-time factor, virtual / `cmd_seconds` | 0.086 (hc04-ref-l2) | 0.088 (hc04-starter-l2) |
| Peak memory, `metrics.json memory_peak_bytes` | 1742061568 bytes = 1661.36 MiB = 1.62 GiB (hc04-ref-l2) | 1737900032 bytes = 1657.39 MiB = 1.62 GiB (hc04-starter-l2) |
| CPU time, `metrics.json cpu_usec` | 294.033 s (hc04-ref-l2) | 285.044 s (hc04-starter-l2) |
| Run result line | `LAB_RESULT scenario=halo variant=level2 passed=1 score=101/101 checks=11/11` (hc04-ref-l2) | `LAB_RESULT scenario=halo variant=level2 passed=0 score=48/101 checks=7/11` (hc04-starter-l2) |

## Not measured

- Container image size and image build time are not in the four hc04 run metrics
  (hc04-ref-l1, hc04-starter-l1, hc04-ref-l2, hc04-starter-l2).
- Separate firmware-build time and Renode-only wall time are not in `metrics.json`
  (hc04-ref-l1, hc04-starter-l1, hc04-ref-l2, hc04-starter-l2); only the whole
  container command time is recorded.