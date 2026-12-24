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
| `passed` | True only if the build did not fail, every required check passed, and the run is not void. |
| `void` | True when the validator's own instrument failed and the run could not be judged. A void run is neither a pass nor a fail. |
| `verdict` | `"pass"`, `"fail"` or `"void"`. Readers that predate `verdict` can fall back to `passed`/`void`. |
| `infrastructure_error` | Present on a void run: `{text, t, events}` (the failure message, its virtual time if known, and the log lines around it). |
| `score` | `{earned, possible, percent}` over the weights of judged checks (a not-judged check counts neither for nor against); `percent` is 0.0 with no checks. |
| `summary` | `"N of M points"` plus the build failure or required-failure counts; on a void run, that the platform could not judge the run, that it does not count, and what to send the instructor (the text and the run id). |
| `run_id` | Present when known (`Results(..., run_id=...)`, `run_info(run_id=...)` or `LAB_RUN_ID` from the platform): the platform run id to quote to the instructor. |
| `build` | `{ok, seconds, warnings, errors, log_tail}` from the compiler log. |
| `run` | Free-form `run_info(**fields)` data, e.g. `virtual_seconds`, `renode_exit`. |
| `checks` | `[{id, title, group, passed, weight, required, detail, evidence, hint}]`; `group` is one of `build`, `functional`, `timing`, `robustness`, `safety`, `security`, `efficiency`; `passed` is `null` for a check that could not be judged. |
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

**Void runs and not-judged checks.** A validator must never turn its own failure into a
pass or into a fail. When the validator's instrument failed (for example a replay that
disagrees with the trusted log), record the affected checks as not judged
(`results.check("thermal", "No module above 60 degC", None, detail="not judged: ...")`) and
mark the run void with `results.infrastructure_error(text, t=..., events=[...])`. The run
writes `void: true`, `verdict: "void"` and `passed: false`, and `write()` returns exit code
3. Not-judged checks show as "not judged" in the report and count neither for nor against
score, task progress, baseline comparison or regressions.

**Starter baseline.** Measure which checks the untouched starter passes (the scenario's
goal check runs the starter anyway), write the ids into `scenario.yaml` as `baseline:`, and
have the validator call `results.baseline(ids)`. The report then shows "Your task: K of M
checks beyond the starter" under the score, tags the starter's checks, and names any of them
that the participant broke. Why: on 2026-12-23 the untouched starter scored 90 % on YubiKey,
73 % on AquaLine and 65 % on HALO level 1.

`write()` prints `LAB_RESULT scenario=... passed=0|1 ... verdict=pass|fail|void` (with
`task=K/M` when a baseline is set) and returns the exit code: **0 pass, 1 fail, 3 void**, so
the entrypoint can exit with it. Rebuild a report alone with
`python3 -m labkit.report OUTPUT_DIR`.

## Mutant matrices: `labkit.matrix`

`prepare` turns a reference tree and a directory of patches into a pack for `lab batch`;
`compare` reads the batch output (or directories of single `lab run`s, with `--label REGEX`)
against EXPECTED. Run both with `--help` for the options.

**EXPECTED**, one format for all scenarios:

```
host-suite: native-tests
crc_ignored: always=bad-record sometimes=-
late_retry: always=busy-retry sometimes=poll-period note=depends on the phase
[level 1]
uds_open: always=- sometimes=- class=not-applicable note=level 1 has no UDS task
[level 2]
uds_open: always=uds-security sometimes=-
```

- `always=` lists the checks that fail at every setting (seed, phase), `sometimes=` those that
  may fail at some; `-` means none. Any other failed check is a mismatch.
- `class=` is `equivalent`, `not-required` or `not-applicable`, for a mutant nothing is meant
  to kill. `note=` takes the rest of the line and comes last. `#` starts a comment.
- `host-suite:` names the checks that come from tests compiled for the host.
- Lines before the first `[level N]` apply to every level; with sections, pass `--level N`.

| Class | Meaning |
| --- | --- |
| `killed-by-run-check` | At every setting a required check outside the host suite fails. |
| `host-suite-only` | Fails at every setting, but at some only through the host suite or a stopped build. |
| `survives` | Passes at one setting or more, and has no `class=`. A grader defect until explained. |
| `equivalent`, `not-required`, `not-applicable` | As declared, and the runs do not contradict it. |
| `mismatch` | Differs from EXPECTED, did not build, was not run at some setting, or a run gave no verdict. |

The exit code is 0 only without `mismatch`, `survives` and `PROBLEM` lines (a failing
`reference` row, a run EXPECTED does not name, an unknown check id); 2 is a usage mistake. Give
the matrix a `starter` row: `compare` then warns when a mutant returns the starter's results to
the letter. Nine GhostTag attacks were counted as killed on 24 December while the image had run
its own starter (`tests/fixtures/gt20rv`).

## Tests

```bash
./.lab run --image renode-lab/pytest:py3.12 --firmware factory/kit \
  --firmware-path /work --cpu 2 --mem 2Gi --id labkit-tests \
  --cmd 'cd /work && python3 -m pytest -q -p no:cacheprovider tests'
```