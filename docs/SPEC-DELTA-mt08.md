# SteadyCut build step 4, evidence for the gate: what changed in mt08 and what the reviewer should change in SPEC.md

One file for the reviewer: what D1 to D7 of the mt08 brief built and measured, what the gate
now says, and what is left for the reviewer and the persona rounds. No image input changed:
`firmware/`, `levels/2/firmware/`, the two statements, `trusted/labkit`, `trusted/tools/{grade,
table,judge,gen_plan,gen_resc}.py`, `trusted/model/motor.py`, `trusted/native/`,
`trusted/renode/` and `docker/` are untouched, so the images of record stay
`renode-lab/steadycut:mt07-l1` and `mt07-l2` and nothing was built. `.git-credentials` was not
opened, printed or changed.

## Done in this task

- **D1/D2, on-target patches and their rows.** Commit `84675679` (alone, before any pod):
  `docs/mt08-prediction.md` and four EXPECTED rows, each the parent's row without
  `host-tests` and with the parent's model option in `note=`. Commit `78acaa3a`:
  `trusted/mutations/l{1,2}/table_one_wrong_on_target.patch` and
  `unit_wrong_by_pole_pairs_on_target.patch` (the parent's C change under
  `#if defined(__arm__)`, the reference's line in `#else`), and `tests/test_on_target.py`.
  The four patches pass `git apply --check` on a copy of their level's reference and the host
  suite is green on each patched tree (level 1 `16 of 16 passed`, level 2 `23 of 23 passed`).
- **D3, the flights of the new rows.** `tests/pack_rows.py` gained `--part named --names ...`
  (commit `e7fcea83`). `mt08-t1` (level 1, 4 rows, wall 139.72 s, peak 937,889,792 B) and
  `mt08-t2` (level 2, 4 rows, wall 145.89 s, peak 947,548,160 B) flew on `mt07-l1` / `-l2`.
  Graded `host-tests` passed in all eight rows (`16 of 16 cases right`, `23 of 23 cases
  right`). Failed run checks were as predicted:
  - level 1 `table_one_wrong_on_target` `@s1`/`@s2`: `commutation`;
    `unit_wrong_by_pole_pairs_on_target` `@s1`/`@s2`: `speed-band`;
  - level 2 `table_one_wrong_on_target@s1`: `commutation,speed-band,stop,hall-trip,over-current-time`;
    `@s2`: `commutation,speed-band,stop,stall-trip,hall-trip,peak-current,over-current-time,overshoot`;
    `unit_wrong_by_pole_pairs_on_target@s1`: `speed-band,hall-trip`; `@s2`: `speed-band`.
  Compare over the mt07 matrix batch and the mt08 batch together: level 1
  `MATRIX mutants=15 killed-by-run-check=12 ... mismatch=0 OK`, level 2
  `MATRIX mutants=26 killed-by-run-check=24 ... mismatch=0 OK`; no line of EXPECTED changed.
- **D4, the margin batches under kit labels.** Commit `7ce5faac` teaches `proof.py` and
  `tests/margins.py` the labels `reference@s<seed>` and `reference@s1-again` (old
  `l<L>s<seed>-reference` and `l<L>s1-again` still read), and adds `--part margins` to
  `pack_rows.py`. `mt08-margins-l1` (wall 724.52 s, peak 997,199,872 B) and
  `mt08-margins-l2` (wall 793.73 s, peak 1,005,162,496 B) each pass `20 of 20 runs` with the
  pair `motor.log equal`; smallest margins 52.0 % (L1 `overshoot`, 3.84 %, seed 5) and 33.8 %
  (L2 `peak-current`, 5.955 A, seed 14). `docs/margins.json` is written again from them:
  every measure, load, worst draw and margin equals mt07's; only processor seconds differ
  (L1 `run-completes` worst 19.563 -> 18.397 s, margin 0.7941 -> 0.8063; L2 22.502 -> 20.9 s,
  margin 0.8548 -> 0.8652), and `drawn` names the mt08 batches.
- **D5, SUPERSEDED.** The candidate file with the 42 old margin labels
  (`l<N>s<seed>-reference` and `l<N>s1-again` at `mt07-margins-l<N>`) is refused by the kit:
  `SUPERSEDED line 22: l1s1-again is a pair row: cannot be superseded`. The 40
  `l<N>s<seed>-reference` lines parse as retired rows, but the two pair-row labels cannot be
  superseded. As D5 directs, the file is left out and the message is reported; gate item (l)
  therefore still lists the old margin labels as runs without a row in EXPECTED.
- **D6, documents.** `docs/SCENARIO.md` and `docs/INSTRUCTOR.md` now say
  `antiwindup_duty_only` is `always=overshoot` (all ten model runs of seeds 1 and 2 and both
  flights; 95 to 99 % of other draws caught) and that `limit_every_10ms_same_step` is only a
  patch in `docs/on-a-limit/`, not a mutant in `l2/`. `docs/TRUSTED.md` and
  `trusted/mutations/README.md` name the new files and patches; this delta and the
  `docs/MEASUREMENTS.md` mt08 section record the measurements.
- **D7, the gate in scratch.** All items PASS except `(g)` (no persona round yet) and `(l)`
  at both levels (the refused SUPERSEDED rows). In particular `(d)` PASS with 4 patches
  carrying `__arm__`, `(k)` PASS at both levels (mt07-l1/l2 built from `9b1108e`; nothing
  that goes into the image differs at the mt08 head), and `(m)` PASS at both levels
  (`reference@s1` and `reference@s1-again` left the same `motor.log`).

## What the reviewer should change in SPEC.md

1. **`antiwindup_duty_only` (section 6, decision 22).** The row is `always=overshoot`, not
   `sometimes=overshoot`: the model fails it in all ten runs of seeds 1 and 2 (both seeds,
   five tick phases) and in both flights (`mt06-m2`, `mt07-m2`); over other draws the model
   catches it on 95 to 99 %, so a participant with this form passes about one draw in 20 to
   100. Its phase dependence is no longer the reason for a `sometimes`.
2. **`limit_every_10ms_same_step` (section 6, known limits).** It is only a patch in
   `docs/on-a-limit/`, not a mutant in `trusted/mutations/l2/` and has no EXPECTED row; the
   other on-a-limit rows are `bang_bang_law` and `limit_on_the_line`.
3. **Host/target split (section 6, rule 8 / decision on host-only rows).** Four patches now
   keep a fault under `#if defined(__arm__)` with the reference in `#else`
   (`table_one_wrong_on_target`, `unit_wrong_by_pole_pairs_on_target` at both levels); the
   host build is the reference and the graded `host-tests` passes in all eight flown rows,
   while the target fails the parent's run checks (`mt08-t1`, `mt08-t2`, compare `mismatch=0
   OK` at both levels).
4. **Margins (section 8, `lab.margins/1`).** `docs/margins.json` is drawn from the
   kit-labelled `mt08-margins-l1`/`-l2` batches; the label form is now `reference@s<seed>`
   and `reference@s1-again`. The numbers stand as mt07's (smallest 52.0 % and 33.8 %); only
   processor seconds moved.
5. **SUPERSEDED / old margin labels (section 6, gate item (l)).** The kit refuses the two
   old pair-row labels (`l<N>s1-again`) in `SUPERSEDED` (`line 22: l1s1-again is a pair row:
   cannot be superseded`), so the 42 mt07 margin labels are not retired and gate `(l)` stays
   UNKNOWN listing them as runs without a row in EXPECTED. Needs a kit rule for retired pair
   rows or a decision by the reviewer; the kit was not bent and the hub was not edited.
6. **Gate state.** `(a)` to `(f)` and `(h)` to `(k)` PASS, `(m)` PASS at both levels; `(g)`
   UNKNOWN (no persona round) and `(l)` UNKNOWN at both levels for the reason above.

## Left for the reviewer and the persona rounds

- A kit/rule decision on the mt07 margin labels (the refused `SUPERSEDED` lines), then the
  first persona round on `mt07-l1` / `mt07-l2` (item (g)).
- The mt08 report with every quoted gate line is `~/lab-reports/20261226/mt08.md`, outside
  the tree.
