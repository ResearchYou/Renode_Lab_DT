# AquaLine measurements

Image: `renode-lab/aqualine:aql10`, digest
`sha256:1695203e4dcff5b7617b6e1ea591ef694a877dd27f93c1a82307845446e151c1`
(build log `renode-lab-aqualine-aql10-20261223T095328Z`).

Definitions used below:

- Build time is `lab build`'s build record (`seconds` in the JSON record, and the wall time of
  the `lab build` command).
- Run wall time is `cmd_seconds` from `metrics.json` (the entrypoint command wall time).
  `wall_seconds` from `metrics.json` is also given; it includes pod scheduling/queue time
  (for `aql10-ref-full` the pod spent 182.69 s queued for quota, `aql10-ref-full`).
- Virtual time is the 30 s Renode run (`RUN_SECONDS=30` in `docker/scripts/entrypoint.sh`);
  each row cites its run id.
- Renode real-time factor = the `Elapsed (wall clock) time` line in the run's `log.txt`
  divided by 30 virtual seconds.
- Peak memory is `memory_peak_bytes` in `metrics.json`; Renode max RSS is the `Maximum
  resident set size (kbytes)` line in the run's `log.txt`.
- Every number is followed by the run id (or build log id) it comes from.

## Build and image

- Build time: 11.3 s server build time (build log `renode-lab-aqualine-aql10-20261223T095328Z`),
  12 s `lab build` command wall time (build log `renode-lab-aqualine-aql10-20261223T095328Z`).
- Image size: 2.71 GiB = 2,912,808,268 bytes (manifest layer sizes plus config); 16 layers
  (registry manifest for `renode-lab/aqualine:aql10`, build log
  `renode-lab-aqualine-aql10-20261223T095328Z`).

## Reference and starter runs

| Run id | Image | Firmware / level | Exit | Run wall (`cmd_seconds`) | Job wall (`wall_seconds`) | Renode elapsed | Virtual time | Real-time factor | Peak memory (pod) | Renode max RSS | CPU seconds |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `aql10-ref-full` | aql10 | reference / full | 0 (`aql10-ref-full`) | 138.587 s (`aql10-ref-full`) | 327.11 s (`aql10-ref-full`) | 109.64 s (`aql10-ref-full`) | 30 s (`aql10-ref-full`) | 3.65x (`aql10-ref-full`) | 2.125 GiB (`aql10-ref-full`) | 1.972 GiB (`aql10-ref-full`) | 298.729 s (`aql10-ref-full`) |
| `aql10-ref-core` | aql10 | reference / core | 0 (`aql10-ref-core`) | 141.345 s (`aql10-ref-core`) | 146.37 s (`aql10-ref-core`) | 116.00 s (`aql10-ref-core`) | 30 s (`aql10-ref-core`) | 3.87x (`aql10-ref-core`) | 2.126 GiB (`aql10-ref-core`) | 1.981 GiB (`aql10-ref-core`) | 296.090 s (`aql10-ref-core`) |
| `aql10-starter-full` | aql10 | starter / full | 1 (`aql10-starter-full`) | 156.582 s (`aql10-starter-full`) | 161.98 s (`aql10-starter-full`) | 106.38 s (`aql10-starter-full`) | 30 s (`aql10-starter-full`) | 3.55x (`aql10-starter-full`) | 2.079 GiB (`aql10-starter-full`) | 1.956 GiB (`aql10-starter-full`) | 367.984 s (`aql10-starter-full`) |
| `aql10-starter-core` | aql10 | starter / core | 1 (`aql10-starter-core`) | 142.751 s (`aql10-starter-core`) | 147.38 s (`aql10-starter-core`) | 113.16 s (`aql10-starter-core`) | 30 s (`aql10-starter-core`) | 3.77x (`aql10-starter-core`) | 2.134 GiB (`aql10-starter-core`) | 1.983 GiB (`aql10-starter-core`) | 307.465 s (`aql10-starter-core`) |
| `as-aql-image-reference` | aql09b | reference / full | 0 (`as-aql-image-reference`) | 158.34 s (`as-aql-image-reference`) | 163.94 s (`as-aql-image-reference`) | 122.70 s (`as-aql-image-reference`) | 30 s (`as-aql-image-reference`) | 4.09x (`as-aql-image-reference`) | 2.096 GiB (`as-aql-image-reference`) | 1.985 GiB (`as-aql-image-reference`) | 344.454 s (`as-aql-image-reference`) |
| `as-aql-image-reference-run3` | aql09b | reference / full | 0 (`as-aql-image-reference-run3`) | 146.071 s (`as-aql-image-reference-run3`) | 150.53 s (`as-aql-image-reference-run3`) | 113.49 s (`as-aql-image-reference-run3`) | 30 s (`as-aql-image-reference-run3`) | 3.78x (`as-aql-image-reference-run3`) | 2.103 GiB (`as-aql-image-reference-run3`) | 1.954 GiB (`as-aql-image-reference-run3`) | 315.146 s (`as-aql-image-reference-run3`) |
| `as-aql-image-reference-platform` | aql09b | reference / full (platform start) | 0 (`as-aql-image-reference-platform`) | 138.175 s (`as-aql-image-reference-platform`) | 143.29 s (`as-aql-image-reference-platform`) | 114.04 s (`as-aql-image-reference-platform`) | 30 s (`as-aql-image-reference-platform`) | 3.80x (`as-aql-image-reference-platform`) | 2.165 GiB (`as-aql-image-reference-platform`) | 2.016 GiB (`as-aql-image-reference-platform`) | 289.214 s (`as-aql-image-reference-platform`) |
| `as-aql-image-reference-core` | aql09b | reference / core | 1 (`as-aql-image-reference-core`) | 139.349 s (`as-aql-image-reference-core`) | 145.38 s (`as-aql-image-reference-core`) | 105.24 s (`as-aql-image-reference-core`) | 30 s (`as-aql-image-reference-core`) | 3.51x (`as-aql-image-reference-core`) | 2.081 GiB (`as-aql-image-reference-core`) | 1.930 GiB (`as-aql-image-reference-core`) | 305.999 s (`as-aql-image-reference-core`) |
| `as-aql-image-starter` | aql09b | starter / full | 1 (`as-aql-image-starter`) | 140.011 s (`as-aql-image-starter`) | 144.50 s (`as-aql-image-starter`) | 112.36 s (`as-aql-image-starter`) | 30 s (`as-aql-image-starter`) | 3.75x (`as-aql-image-starter`) | 2.043 GiB (`as-aql-image-starter`) | 1.960 GiB (`as-aql-image-starter`) | 298.500 s (`as-aql-image-starter`) |

`as-aql-image-reference-core` exited 1 on the old image because the validator demanded F1, F3
and F5 evidence that the core fault mask does not inject; `aql10-ref-core` exits 0 with the
19 core-level checks.

## Pytest

- `aql10-pytest`: 80 tests passed in 1.96 s (`aql10-pytest`), 2.143 s command time
  (`aql10-pytest`), 50,933,760 B peak memory (`aql10-pytest`). The baseline before this change
  was 79 passed in 1.63 s (`as-aql-tools-pytest`).