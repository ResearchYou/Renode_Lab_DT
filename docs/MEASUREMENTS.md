# Measurements

Every value below is copied from that run's `metrics.json`; CPU seconds is the same run's
`cpu_usec` divided by 1,000,000 (the exact `cpu_usec` field is shown too). Exit codes are the
run's `exit_code` field. The run directories are under `~/lab-runs/bms05/` and
`~/lab-runs/bms06/`.

| Run id | exit_code | wall_seconds | memory_peak_bytes | cpu_usec | CPU seconds (`cpu_usec` / 1e6) |
|---|---:|---:|---:|---:|---:|
| bms05-ref | 0 | 227.78 | 2803597312 | 542859291 | 542.859291 |
| bms05-starter | 1 | 179.83 | 2572357632 | 367356476 | 367.356476 |
| bms05-broken | 1 | 44.99 | 607559680 | 89295057 | 89.295057 |
| bms05-startertests | 0 | 4.38 | 22867968 | 619542 | 0.619542 |
| bms06-native | 0 | 4.4 | 22507520 | 603318 | 0.603318 |

Sources: `~/lab-runs/bms05/ref/metrics.json`, `~/lab-runs/bms05/starter/metrics.json`,
`~/lab-runs/bms05/broken/metrics.json`, `~/lab-runs/bms05/startertests/metrics.json`,
`~/lab-runs/bms06/native/metrics.json`.