# What build step 3 measured against the SPEC (mp07)

No sentence of the SPEC, `panel.py`, `PanelPlant.cs`, `grade.py`, `judge.py` or `checks.py` was
changed; no limit or check was tuned. The reference firmware, the level 2 starter and the
helpers are as the brief lists; runs are under `~/lab-runs/mp07/`, the report is
`~/lab-reports/20261226/mp07.md`.

## Reference firmware and starter (R1, R2)

`reference/firmware-l1/src` holds R1..R4 and R15 only; `reference/firmware-l2/src` holds R1..R15.
Both build with zero warnings under the Zephyr `-Wall -Wextra` build (`mp07-p4l1`, `mp07-p4l2`:
`BUILD_OK l1ref warnings=0`, `BUILD_OK l2ref warnings=0`). The loop keeps a 10 ms grid with an
absolute next time and resets `next = now + 10000` after a late pass; all four debouncers are
initialised with `mp_debounce_init` and stepped with `mp_debounce_step`; a display row is
written only when its 24 columns changed. `levels/2/firmware/src` is the level 1 reference plus
five standalone `TODO(level 2)` comment lines; `levels/1/LEVEL` and `levels/2/LEVEL` hold `1`
and `2`.

## Typed lines (R3)

`trusted/tools/typed_lines.py STARTER REFERENCE` counts non-blank lines added with `difflib`,
line by line:

| Level | Starter | `mp_pure.c` | `medpanel.c` | Total | SPEC estimate (+20 %) | Cap |
|---|---|---:|---:|---:|---:|---:|
| 1 | `firmware/src` | 47 | 114 | **161** | 216 | 250 |
| 2 | `levels/2/firmware/src` | 0 | 101 | **101** | 110 | 250 |

Both are under the cap (L1 55 below the SPEC estimate, L2 9 below); the reference was not
trimmed. `tests/test_reference.py` prints these counts and checks the tree shape, the absence
of `#if`/`#ifdef` and smoke switch names in `reference/` and `levels/`, the starter equality
apart from `TODO(level 2)` lines, and runs `firmware/tests/run.sh` plus five returned-value
host-suite draws against both reference `mp_pure.c` files with `cc`.

## P1..P3 (`mp07-podA`)

`grade.py` on the references passes 17 of 17 at level 1 (seeds 1, 2, 3; exit 0 each) and 36 of
36 at level 2 (seeds 1, 2, 3; exit 0 each). The level 2 starter at level 2 fails seeds 1, 2, 3
with exit 1, score 14/36 (13 of the 35 SPEC points plus `trusted-inputs`), and exactly the nine
checks `onset hysteresis spike latch ack silence resound buzzer lamp` fail; `build`, `host-tests`,
`run-completes`, `encoder`, `step`, `status` and `priority` pass. On the host model the level 1
policy on the 40 level 2 plans fails the same nine checks on all 40 seeds. The starter was not
changed to fit.

## P4 (`mp07-p4l1`, `mp07-p4l2`)

Both references pass 40 of 40 seeds on their own level (`judge.py`: 80 of 80 logs pass, every
exit 0). The first flight of each pod is the plain smoke at seed 1 through the same script:
`l1s1-cal` md5 `b64a57033665...` (500 lines) and `l2s1-cal` md5 `6b409831a2b0...` (576 lines),
the calibration values. The worst margins over the 80 runs are in
`~/lab-reports/20261226/mp07.md`; all are at least 26.75 %. The twin's timed values sit about
0.5 to 0.6 ms above the model's worst values because its absolute loop wakes on the 10 ms grid
about 1.0 ms after the plant's 20 ms grid while the model's phase `fphase` is at most 0.4 ms;
the loop period measured from `BZ` edges of one level 2 run is 9997.3 / 9999.9 / 10000.0 us
(least / median / most).