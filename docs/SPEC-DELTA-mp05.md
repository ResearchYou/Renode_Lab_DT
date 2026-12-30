# What step 2's first half added against the SPEC (mp05)

No sentence of the SPEC or of `panel.py` was changed; no limit or check was tuned and
`PanelPlant.cs`, the harness firmware and the student stubs were not changed. Runs are under
`~/lab-runs/mp05/`; the report is `~/lab-reports/20261226/mp05.md`.

## The model in the tree (D1)

`trusted/model/panel.py` is a byte copy of the hub's
`factory/plans/medpanel/panel.py` at hub commit `77226fb4` (sha256
`850cdbfba818762e0f0e9e7a5e22b5862c77faad90d3bc032c870bc1a9144738`). `judge.py` and
`gen_plan.py` take `trusted/model/panel.py` when it exists and keep `MP_HUB` / the hub path as
fallback; `stage.sh` stages the tree copy (falling back to the hub only when it is absent).
`tests/test_model_copy.py` pins the sha256 and checks both tools resolve the tree copy.
Calibration: `gen_plan.py --level 1/2 --seed 1` writes `plan.txt` byte-equal to
`~/lab-runs/mp04/m1m7a/output/output/{l1s1-plain,l2s1-plain}/plan.txt` (`cmp` empty both).

## The plan in range (D2)

`tests/test_plan_range.py` checks all 4000 plans of levels 1 and 2 over seeds 1..1000 and
50001..51000 against the SPEC section 2/4 ranges, `medpanel.h`'s `int16_t` pump fields and
`PanelPlant.cs`'s parser/types/register widths, including the section 4 counts (137..211
edges, 2 push presses one even/one odd, 4 spikes, 4 off + 4 on hovers, 4 turns 2/2, 4 ack,
2 silence). It also round-trips `gen_plan.model_text` through its own parser, which rejects an
unknown keyword as `PanelPlant.cs:221` does. Result: 4000/4000 plans and 44 000 top-level
field groups in range, 4000/4000 texts round-trip, unknown keyword rejected. The table of
allowed ranges and drawn minima/maxima per level is in the report (`mp05.md`). No field was
out of range. Smallest/largest extremes touched: edge count 137 and 211 (level 1 both, level 2
139..209), `fphase` 0/400, `end` 20700000 us, init reservoir 500, flow 140, battery 100,
occlusion pressure change 489, air 109, reservoir change 19, battery change 4.

## The host suite (D3)

`firmware/tests/test_pure.c` has 21 named cases (19 from the worker, 2 added at the review): 7 `mp_decode_step`, 2
`mp_debounce_init`/`mp_debounce_step` scenarios (9 step rows), 6 `mp_alarm_true` and 6
`mp_priority`, exactly the worked examples of SPEC section 7's table for the four pure
functions. `firmware/tests/run.sh [FILE.c]` compiles `src/mp_pure.c` (or FILE) with the host
`cc` using the small `firmware/tests/shim/medpanel.h` shim (provides `ARG_UNUSED` and includes
the real harness header), prints `ok name` / `FAIL name: expected, got` per case and a count
line, and exits 0 only if all pass. `trusted/tools/host_suite.sh [FILE.c [CFLAGS...]]` runs the
same suite in a pod. `tests/test_host_vectors.py` parses the cases from `test_pure.c` and
recomputes every expected value with `panel.decode_step`, `panel.Debounce`, `panel.alarm_raw`
and `panel.priority_idx`; editing one expected value by hand fails it
(`test_pure.c:16 decode_cw_0_2: expected 2, model 1`), and the value was restored.

The smoke `trusted/smoke/smoke/mp_pure.c` gained only the three wrong-file switches
`WRONG_DECODE_REVERSED`, `WRONG_THRESHOLD_GT`, `WRONG_DEBOUNCE_NONE`; with none defined
`gcc -E -P` of the file is byte-identical to the committed tree. The existing
`priority_lowest` arm was changed from `<` to `<=` so it picks the later index on an equal-rank
tie; without that the four SPEC worked priority examples all return the same result for
`priority_lowest` and no case rejects it. Its preprocessed output is in the inactive `#ifdef`
arm, so the default preprocessed text is unchanged. Proven in pod `mp05-proof1` and with `cc`
on the relay: stubs `19 cases, 6 passed, 13 failed` (six pass by chance:
`decode_none_0_3`, `decode_none_1_1`, `alarm_pressure_449`, `alarm_reservoir_31`,
`debounce_glitch_5ms`, `priority_none`); smoke `19 cases, 19 passed, 0 failed`;
`priority_lowest` `19 cases, 18 passed, 1 failed` (`priority_both_high`);
`WRONG_DECODE_REVERSED` `19 cases, 14 passed, 5 failed`; `WRONG_THRESHOLD_GT`
`19 cases, 15 passed, 4 failed`; `WRONG_DEBOUNCE_NONE` `19 cases, 17 passed, 2 failed`.

## The validator's void rules (D4)

`tests/test_void.py` is one parametrised test over the 499 prefixes (cut after lines 1..499 of
`tests/data/l1s1-flown.panel.log.gz`), the log with its first `STAMP` line removed, the whole
log, and the silent model flight at seed 1 for both levels. All 499 cut points and the
missing-stamp log raise `panel.Void`; there is no non-void cut point. The whole log passes;
the silent flight is not void and fails 5 of 6 checks at level 1 and 13 of 14 at level 2 (all
but `run-completes`). `panel.py` is unchanged.

## Changed at the review: `priority_lowest` stays the model's mistake, and the SPEC gets two examples

The worker found that SPEC section 7's four `mp_priority` examples do not tell `priority_lowest`
from the reference (none of them has two active conditions of different priority), and changed
the switch's comparison from `<` to `<=` so that the tie example `{1,1,0,0} -> 0` would catch
it. That made the switch a different mistake from `panel.py`'s `priority_lowest` (strict `<`,
first index among equals) and from the code flown in `mp04-parta2`. The switch is back to `<`.
The gap was in the examples: SPEC section 7 now also has `{0,1,1,0} -> 1` (air, high, over
reservoir, medium) and `{0,0,1,1} -> 2` (reservoir, medium, over battery, low), and
`test_pure.c` has them as `priority_air_over_res` and `priority_res_over_bat`.

With 21 cases, `cc` on the relay (the pod's rows above are the 19-case suite):
stubs `21 cases, 6 passed, 15 failed`; smoke `21 cases, 21 passed, 0 failed`; `priority_lowest`
`21 cases, 19 passed, 2 failed` (the two new cases); `WRONG_DECODE_REVERSED` 5 failed;
`WRONG_THRESHOLD_GT` 4 failed; `WRONG_DEBOUNCE_NONE` 2 failed.

## Decided at the review: one contract for `mp_debounce_step`

SPEC section 3 accepted a 5 ms window, a 50 ms window and an edge-lockout debouncer, and section 7
fixed the output of the pure debouncer at 130 ms for a contact that closes at 100 ms. Both cannot
hold for one function: a red host suite ends the run, so a student with an accepted 50 ms window
would fail before the simulation. `mp_debounce_step` now has one contract, a 30 ms stable window,
written in `mp_pure.h`, and the host suite judges it exactly. The run checks still accept every
key-debounce method of section 3: a firmware may debounce its keys in `medpanel.c` with another
method, as the matrix's alternatives do, with a correct `mp_debounce_step` beside it.

## Found at the review: the starter did not compile

`firmware/src/mp_pure.c` used `ARG_UNUSED`, which only a Zephyr header defines, and includes
`mp_pure.h` alone. The target build stopped with "implicit declaration of function 'ARG_UNUSED'"
(`mp05-review-stub`); no pod before had built the stubs, every one had the smoke firmware laid over
them. The host suite did not show it because its shim defined the macro. The stub now casts to
`void`, and the shim is gone: `medpanel.h` needs nothing from Zephyr, so the suite compiles the file
against the same headers as the target. The untouched starter builds with 0 warnings in
`mp05-review-stub2`, runs to the end of the plan and fails what the silent firmware fails.
