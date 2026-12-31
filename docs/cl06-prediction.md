# cl06: predicted starter results, typed-line counts and margins

Written 31 Dec 2026 05:46 local, before the first pod of cl06 (not edited afterwards).
Predictions come from `factory/plans/cargolog/SPEC.md`, `docs/TRUSTED.md`, `docs/SPEC-DELTA-cl0*.md`,
`trusted/model/cargo.py`, `trusted/tools/grade.py` and the PartiSafe build-step-3 report; no pod of
cl06 has run yet.

## Starter checks

| Run | Build | `host-tests` | Run checks |
|---|---|---|---|
| level 1 starter at level 1 (`grade.py`) | pass | **fail** (all 229 cases: `cl_code`/`cl_pack` do nothing, `cl_correct` returns `CL_BROKEN`, `cl_check` returns `CL_BAD`, `cl_newer` returns false) | not run: a red host suite stops the grade before flight (`host-tests` only failed, 2/24) |
| level 1 starter at level 1 with `CL_RUN_ANYWAY=1` | pass | **fail** | `answers`, `stored`, `program-once`, `marks`, `durable`, `torn`, `correct`, `image` fail; `run-completes` passes; the cause of all eight is `cl_start` sleeping for ever and the write/read stubs answering `full`/`empty`, so the bench gives up after three requests |
| level 2 starter at level 2 (`grade.py`) | pass | pass (it is the level 1 reference's `cl_pure.c`) | **`answers`** fails: the level 1 translation layer has no collection and never erases, so the one factory-bad sector leaves 15 x 16 = 240 blank pages and write 241 onwards answers `full` in a plan with 802 writes. `double` is expected to pass because two flips produce `CL_BAD` and `cl_read` answers `damaged`. Expect 30/33. |

The level 2 starter's `cl_ftl.c` is the level 1 reference plus `TODO(level 2)` comment lines, so its
host suite and level 1 storage path are correct; only space reuse (collection/spare/erase-failure
retirement) is missing.

## Guessed typed-line counts

| File | L1 guess | L2 guess |
|---|---:|---:|
| `cl_pure.c` | 105 | 0 |
| `cl_flash.c` | 65 (about 25 after moving `cl_flash_id`, `cl_flash_read` and the SPI setup into the level 1 starter) | 0 |
| `cl_flash.h` | 8 | 0 |
| `cl_ftl.c` | 155 | 95 |
| total | about 333 (about 293 after the move) | about 95 |

Both levels are guessed to be over the 250 cap before the allowed move at level 1; after the
move level 1 may still be slightly over 250 and will be reported if so.

## Smallest margin

Predicted from the host model on seeds 1..40: level 1 programs 124 pages of the 256 the chip has
(margin 52 %); level 2 erases 63 of 250 (margin 75 %); level 2 longest answer about 35 ms of 400 ms
(margin 91 %). The smallest margin is therefore expected to be **level 1 pages programmed, about
52 %**, and every limited row is expected to be at least 25 % away from its limit.
