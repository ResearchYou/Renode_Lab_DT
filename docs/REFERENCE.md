# MedPanel references and starters (build step 3)

Two reference firmwares are the standard a participant is measured against; neither is in the
participant surface (`trusted/` and `tests/` are never shipped; `levels/` gives the level 2
starter tree). Both compile cleanly with `-Wall -Wextra` in the Zephyr build, use the same
`mp_pure.c` (30 ms stable-window debouncer, full signed quadrature table, raw trip truth table,
priority selector) and share the level 1 input, rate, display and push-step code.

| Tree | What it is | Requirements |
|---|---|---|
| `reference/firmware-l1/src` | level 1 reference | R1..R4 and R15: quadrature rate, row 0 rate/flow/step, row 1 raw truth table with the highest priority, push switch step 1/10 |
| `reference/firmware-l2/src` | level 2 reference | R1..R15: 100 ms qualification with hysteresis on both edges, latch, acknowledge, silence and re-alarm, per-priority buzzer, lamp |
| `levels/1/LEVEL`, `levels/2/LEVEL` | the level numbers | `1` and `2` |
| `levels/2/firmware/src` | level 2 starter | the level 1 reference with standalone `TODO(level 2)` comment lines where the new work goes |

`firmware/src` remains the level 1 starter (the stubs). `trusted/tools/typed_lines.py STARTER
REFERENCE` counts, with `difflib` line by line, the non-blank lines each reference adds to its
starter's `mp_pure.c` and `medpanel.c`. Measured (see `docs/SPEC-DELTA-mp07.md` for the count
against the SPEC's 216 / 110 estimates):

```
level 1 (firmware/src -> reference/firmware-l1/src): mp_pure.c 47, medpanel.c 114, total 161
level 2 (levels/2/firmware/src -> reference/firmware-l2/src): mp_pure.c 0, medpanel.c 101, total 101
```

Both totals are under the 250 cap. `tests/test_reference.py` checks the tree shape, that no
reference or level file has `#if`/`#ifdef` or a smoke switch name, that the level 2 starter
equals the level 1 reference once `TODO(level 2)` lines are removed, prints the counts, and
runs the sample suite and five returned-value host-suite draws against both reference
`mp_pure.c` files with the host `cc`.

Both reference loops keep a 10 ms grid with an absolute next time: `next` starts at
`mp_now_us() + 10000`, each pass sleeps for `next - now` when that is positive, and at the end
of the pass `next += 10000`; if the pass came late (`next <= now` after the increment) `next` is
set to `now + 10000` instead of catching up with a burst. Every debouncer is initialised with
`mp_debounce_init`; the encoder and the silence, acknowledge and push keys are all debounced
with `mp_debounce_step` exactly as `panel.py`'s `Policy("reference")` does. A display row is
written only when its 24 columns changed.

`trusted/tools/stage.sh` stages `reference/` and `levels/` as well, and `run_cluster.sh`
accepts a `src` that names a directory under `$WORK/src` (beside `smoke` and `stub`) so a pod
can build the level references directly.