# labkit

Shared helpers for lab scenarios: one machine-readable result format (`results.json`), one
self-contained HTML report every scenario and the IDE panel can show, log parsing and a small
Renode monitor-script builder. Standard-library Python only; install it into the base image at
`/opt/labkit` and `import labkit` from harness code (never from participant paths).

## results.json (`schema: "labkit.results/1"`)

| Field | Meaning |
| --- | --- |
| `scenario` | `{id, title, variant}`. `id` is lowercase `[a-z0-9_-]`, at most 64 characters. |
| `generated_at` | UTC timestamp of `write()`. |
| `passed` | True only if the build did not fail and every required check passed. |
| `score` | `{earned, possible, percent}` over check weights; `percent` is 0.0 with no checks. |
| `summary` | `"N of M points"` plus the build failure or required-failure counts. |
| `build` | `{ok, seconds, warnings, errors, log_tail}` from the compiler log. |
| `run` | Free-form `run_info(**fields)` data, e.g. `virtual_seconds`, `renode_exit`. |
| `checks` | `[{id, title, group, passed, weight, required, detail, evidence, hint}]`; `group` is one of `build`, `functional`, `timing`, `robustness`, `safety`, `security`, `efficiency`. |
| `metrics` | `[{name, value, unit, group, target}]`. |
| `series` | `[{id, title, x_label, y_label, step, points, bands}]`; at most 2000 downsampled points. |
| `timeline` | `[{t, source, level, text}]` sorted by `t`; above 500 events the middle is summarised. |
| `logs` | `[{name, path, missing, tail}]`; tails are cut to 400 characters per line. |
| `task` | Only when the validator called `baseline([...])`: `{baseline_ids, unknown_baseline_ids, checks_passed, checks_total, points_earned, points_possible, percent, regressions}`. Counts the checks the untouched starter does not pass; `regressions` are checks the starter passed and this firmware does not. Each check then also carries `in_starter`. `score` and `passed` are unchanged. |

## Usage in a validator

```python
#!/usr/bin/env python3
from pathlib import Path
from labkit import Results

def main() -> int:
    out = Path("/workspace/output")
    results = Results("stm32-modbus-water-plant", "Water plant")
    results.build(True, seconds=12.3, log_path=out / "build.log")
    results.check("crc", "Frames carry a valid CRC-16", crc_ok, weight=2,
                  detail=f"{valid}/{total} frames", hint="Modbus CRC starts at 0xFFFF.")
    results.check("watchdog", "Watchdog resets a hung PLC", wd_ok, group="safety", required=False)
    results.metric("poll_period_ms", mean_ms, unit="ms", group="timing", target="<= 110")
    results.series("tank", "Tank level", samples, x_label="virtual time (s)", y_label="cm")
    results.event(0.123, "plc", "boot")
    results.log("PLC UART", out / "plc-uart.log")
    results.run_info(virtual_seconds=10.0, renode_exit=0)
    return results.write(out)
```

**Starter baseline.** Measure which checks the untouched starter passes (the scenario's
goal check runs the starter anyway), write the ids into `scenario.yaml` as `baseline:`, and
have the validator call `results.baseline(ids)`. The report then shows "Your task: K of M
checks beyond the starter" under the score, tags the starter's checks, and names any of them
that the participant broke. Why: on 2026-12-23 the untouched starter scored 90 % on YubiKey,
73 % on AquaLine and 65 % on HALO level 1.

`write()` prints `LAB_RESULT scenario=... passed=0|1 ...` (with `task=K/M` when a baseline is set) and returns 0 when the run passed,
else 1, so the entrypoint can exit with it. Rebuild a report alone with
`python3 -m labkit.report OUTPUT_DIR`.

## Tests

```bash
./.lab run --image renode-lab/pytest:py3.12 --firmware factory/kit \
  --firmware-path /work --cpu 2 --mem 2Gi --id labkit-tests \
  --cmd 'cd /work && python3 -m pytest -q -p no:cacheprovider tests'
```