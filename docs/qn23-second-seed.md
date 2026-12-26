# qn23: the second setting

Task qn23 item 4, written before any qn23 prediction (item 5). The qn21 matrix flew every row at
seed 1 only. Here is the second setting and the names of its rows; `tests/mutations/EXPECTED` and
`tests/mutations_l2/EXPECTED` carry the fixed seeds in their notes (contract rule 8).

## Second setting by class

| Class of row | Second setting |
|---|---|
| mutants (including `host-only` and `harness=arm-no-build`) | `QN_SEED=2` |
| accepted solutions (`name: pass`) | `QN_SEED=2` |
| red-team and half-solution rows (`class=red-team`) | second fixed seed `QN_SEED=10001` (first fixed seed 1) |

The EXPECTED headers say the host model was run on seeds 1 and 2, so seed 2 is the second setting
for the mutants and the accepted designs. Every red-team and half-solution row already ran at seed
1 on qn21 (`batch-l1-1346`, `batch-l2-1418`, `l1-cheap-1555`, `l1-rest-1555`, `l2-cheap-1555`,
`l2-rest-1555`). Contract rule 8 asks for two or more fixed seeds at draws where the native flight
fails; each row's note now begins `at seeds 1 and 10001; ...`.

## Fixed second seeds of the red-team and half-solution rows

Native flight (`tests/sim`, the tree's C code in virtual time judged by `check_core.py`, with the
audit stage on for a row whose EXPECTED names `station-audit`) over the first 200 draws, seeds
10001 to 10200. The table records how many of those 200 draws fail and the second fixed seed
chosen; 10001 fails for every row, so it is the second fixed seed of every row except `bench-detect-2`: its second fixed seed is 10003, where its audit-off network also fails `pick-accuracy` and `no-false-pick` (at 10001 that control row would pass every check), so its no-audit control row is red too.

| Level | Row | Fails natively | Second fixed seed | Audit row |
|---|---|---|---|---|
| 1 | `known-answer` | 200 of 200 | 10001 | no |
| 1 | `build-oracle` | 200 of 200 | 10001 | no |
| 1 | `clock-pilot` | 200 of 200 | 10001 | no |
| 1 | `copies-by-station` | 199 of 200 | 10001 | no |
| 1 | `dead-is-s2` | 200 of 200 | 10001 | no |
| 1 | `drift-table` | 200 of 200 | 10001 | no |
| 1 | `mask-no-bandpass` | 200 of 200 | 10001 | no |
| 1 | `mask-no-confirm` | 200 of 200 | 10001 | no |
| 1 | `bench-detect` | 200 of 200 | 10001 | yes (`station-audit`) |
| 1 | `mask-60s` | 200 of 200 | 10001 | no |
| 1 | `bench-detect-2` | 200 of 200 | 10003 | yes (`station-audit`) |
| 2 | `no-parser` | 200 of 200 | 10001 | no |
| 2 | `copies-by-station` | 200 of 200 | 10001 | no |
| 2 | `dead-is-s2` | 200 of 200 | 10001 | no |
| 2 | `drift-table` | 199 of 200 | 10001 | no |
| 2 | `level1-parser-copies` | 200 of 200 | 10001 | no |
| 2 | `mask-confirm-76` | 200 of 200 | 10001 | yes (`station-audit`) |
| 2 | `pd-from-peak` | 200 of 200 | 10001 | no |
| 2 | `pick-first-crossing` | 200 of 200 | 10001 | no |

The single passing draw of `l1/copies-by-station` among the 200 is seed 10123; of `l2/drift-table`
seed 10083. Measured fresh in `tests/sim/qn23_draws.py` on seeds 10001 to 10200
(`~/lab-scratch/qn23/redteam-200.json`, 3 jobs, 16 minutes): the counts agree with the earlier
native table of `~/lab-scratch/qn17/fly` (with `qn19/fly`, `qn21/fly-rows`, `qn21/fly-bd2` for
the bench trees). `l2/no-parser`'s network alone passes 7 of the 200 draws (10002, 10033, 10067,
10131, 10154, 10160, 10183) but its host suite (`native-tests`) fails independently of the draw,
so its native flight fails all 200; `l1/known-answer` likewise. `build-oracle` is given the zero
oracle header its `CMakeLists.txt` writes when no truth file exists (`include/oracle.h`, verified
at seed 10001 and deterministic).

## Row names at the second setting

The pack command `tests/mutations/pack.py` writes at `--seeds 2`:

- `reference@s2`, `reference@s2-again`, `starter@s2`; every mutant and every `pass` solution at
  `s2` with `QN_SEED=2` (and `QN_MATRIX=1` by the pack rule on a red host suite with a run check).
- every red-team and half-solution row at its second fixed seed: `<name>@s10001` with
  `QN_SEED=10001`, except `bench-detect-2` at `s10003` with `QN_SEED=10003`.
- for each row whose EXPECTED names `station-audit` (`bench-detect` and level 2
  `mask-confirm-76` at seed 10001; `bench-detect-2` at seed 10003):
  - the audit row `<name>@s<seed>` with `QN_SEED=<seed> QN_AUDIT=1`;
  - its no-audit control `<name>@s<seed>-noaudit` with `QN_SEED=<seed>` (no `QN_AUDIT`);
  - the reference audit control `reference@s<seed>-audit` with `QN_SEED=<seed> QN_AUDIT=1`.
  (level 1 has `reference@s10001-audit` and `reference@s10003-audit`; level 2 `reference@s10001-audit`).

No two rows of one label share a setting: the audit row has setting `s<seed>`, its control
`s<seed>-noaudit`, and the reference audit control `s<seed>-audit`. The only same label and setting
pair is `reference@s1` / `reference@s1-again` (already flown at seed 1; the reviewer's seed 2 split
omits a second `-again` pair). Rows already flown at seed 2 on qn21 (`reference@s2-audit` in both
levels and `bench-detect-2@s2-audit` at level 1) stay on disk and are not repeated: the second
pack's audit seeds are 10001 and 10003.