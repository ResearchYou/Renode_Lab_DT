# What step 2's second half added against the SPEC (mp06)

No sentence of the SPEC or of `panel.py` was changed; no limit or check was tuned and
`PanelPlant.cs`, the harness firmware, the smoke firmware and the student stubs were not
changed. Runs are under `~/lab-runs/mp06/`; the report is `~/lab-reports/20261226/mp06.md`.

## The grader (G3, G4)

`trusted/tools/grade.py` follows SANDBOX.md's order: assemble the participant's tree with
`trusted/given/` put back (a copy of `firmware/` without `src/mp_pure.c`, `src/medpanel.c` and
`tests/`), build and run the returned-value host suite as uid 61234 in a `Sandbox`, check the
recorded manifest, draw the seed only after the sandbox has closed (`MP_SEED` replays it), write
the plan with `panel.draw`, fly Renode with `labkit.resc.run_renode` (`hold_stdin=True`, the same
`--disable-xwt --console --plain` arguments as MeterLink), judge the ending with
`labkit.completion` on `panel.log` (`STAMP` as the stamped line, the model's own `END`,
`PANEL_PLANT_FINISHED` in `renode.log`, the script's end marker) and judge the log through
`trusted/tools/checks.py` and `judge.judge`. Exit 0 pass, 1 fail, 3 void. The Renode script is
written with `labkit.resc.Resc` and has the lines of `gen_resc.py`'s script (platform, plant
wiring, display, chip select, buzzer, lamp, quantum 100 us, advance immediately, serial
execution) plus `Resc.finish`'s end marker. `HARNESS = Path(__file__).parents[1]` and
`MP_HUB` names `HARNESS/model` before `judge` is imported, so the model is found in the image as
well as in a staged tree. The environment is `MP_FIRMWARE`, `MP_OUT`, `MP_LEVEL` or the file
`level/LEVEL` (default 1), `MP_SEED`, `MP_RUN_ANYWAY=1`, `MP_WALL_LIMIT_S`.

Limits for now: wall 300 s and `CPU_BUDGET_S = None`, with the comment that step 4 measures both;
the 300 s wall matches the brief and no processor budget is applied until then. `results.json`
gets `evidence_files: ["panel.log"]` through a `Results` subclass in `grade.py` (the brief's G4;
labkit 1.7.0 writes that key in `scenario.yaml` only, as noted in `SPEC-DELTA-lk05.md`).
`panel.log`, `plan.txt`, `console.log`, `renode.log` and `run.resc` go to the output, along with
`build.log` and `host_tests.log`.

## The check table (G2)

`trusted/tools/checks.py` has the 17 checks of SPEC section 5 with their groups, weights equal to
`panel.WEIGHT` and titles. Level 1 is `build`, `host-tests`, `run-completes`, `encoder`, `step`,
`status`, `alarm`, `priority` (16 points); level 2 replaces `alarm` with the nine level-2 checks
`onset`, `hysteresis`, `spike`, `latch`, `ack`, `silence`, `resound`, `buzzer`, `lamp` (35
points); `trusted-inputs` is recorded separately by `Manifest.check` (weight 1, group security),
so P1 scores 17/17 and P2 36/36. SPEC section 5's reading-order sentence omits `alarm` even
though its table has the check; it is placed after `status` before `priority` (the only level-1
place between its neighbours in the table). `rows()` calls `judge.judge` once and turns its
result into rows whose failed detail is the validator's first reason with its time; `record()`
skips `run-completes`, which `completion.judge` already recorded, and takes group, weight and
title from the table.

## The host suite (G1)

`trusted/native/suite.py` and `driver.c` return only raw values; expected values come from
`trusted/model/panel.py` and are judged on the root side by `labkit.hostjudge`. Cases are the
same at both levels: `mp_decode_step` all 16 state pairs; `mp_priority` all 16 flag sets;
`mp_alarm_true` for each of the 4 conditions at threshold - 1, threshold, threshold + 1 and 5
random values, with the other three pump fields on both sides of their own thresholds (the
larger side alternates across the 8 cases of each condition, so a function reading a wrong field
fails); `mp_debounce_step` 12 sequences of 8 to 20 calls with rising times below 2**32: 3 with a
value decided at exactly 30000 us, 3 with a value held exactly 29999 us and rejected, 3 with
5..20 ms bounces, 3 mixed. The driver fills the struct with 0xA5 and calls the participant's
`mp_debounce_init` before a sequence (found at the review: it first zeroed the struct itself, so an
empty init passed). It resets `*out` to 0 before a sequence and keeps it between
calls, so a function that writes it only on a change and one that writes `stable` always both
match the model's `(changed, stable)` after every call. A draw has 201..249 cases (fixed 76
header cases plus the random-length debounce sequences).

Calibration in `mp06-podb`/`mp06-podA`: P1 smoke L1 s1 passes 17/17 and P2 smoke L2 s1 passes
36/36; their `plan.txt` is byte-equal to `mp04-m1m7a`'s `l1s1-plain`/`l2s1-plain` and their
`panel.log` md5 values are `b64a57033665dfad3a8b2c5c906137b1` (500 lines) and
`6b409831a2b027de766a0a31808ce230` (576 lines), byte-equal to mp04. On the relay with `cc`, 20
draws per file: plain smoke fails 0/20; `priority_lowest`, `WRONG_DECODE_REVERSED`,
`WRONG_THRESHOLD_GT`, `WRONG_DEBOUNCE_NONE` and a scratch fifth that reads the air field for
every condition each fail 20/20 draws.

At the review, after the change of the driver, `mp06-review-a` flew four rows at seed 1: smoke level 1 passes 17/17 and
level 2 36/36 with the same `panel.log` md5 values, the starter fails `host-tests`, and smoke with an empty
`mp_debounce_init` fails `host-tests` (0 failed cases with the driver as it was before).
