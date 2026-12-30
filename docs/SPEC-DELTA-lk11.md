# MeterLink lk11: twin findings against the host model at level 2

No sentence of the SPEC, `trusted/model/link.py`, `trusted/tools/checks.py`,
`trusted/tools/judge.py` or `trusted/renode/ReaderPeer.cs` was changed, and no limit was
touched. Runs: `lk11-cal` (3 calibration rows), `lk11-matrix1` (30 rows) and `lk11-matrix2`
(30 rows), compared together; `lk11-build` and `lk11-build2` (builds of the 28 trees). Results
are in `~/lab-runs/lk11/`.

## No twin difference and no EXPECTED correction at level 2

All 60 rows of `lk11-matrix1` plus `lk11-matrix2` matched `trusted/mutations/EXPECTED`
(`labkit.matrix compare --level 2` exit 0, `mismatch=0`). Every mutant's named check failed at
both seeds on the twin, every accepted alternative passed at both seeds, and the reference
passed all checks; `starter` failed `host-tests`. The first EXPECTED
(`docs/lk11-EXPECTED-first.txt`) therefore needed no `note=`, no `sometimes` correction for a
twin-only check, and no D5 repair of a flown row.

The byte-log-order difference that caused the level 1 `fcs_unchecked@s1` finding did not change
any level 2 row: the model's `no_modulo` and other level 2 rows agreed with the twin's
`reader.log` verdicts as flown.

## Patches repaired after `lk11-build` (not a SPEC delta)

`lk11-build` reported one warning in each of `dup_accepted` (`unused variable 'ns'`) and
`rnr_as_rr` (`unused variable 'kind'`). Both patches removed the now-unused declaration; the
repaired trees built with 0 warnings in `lk11-build2`. No matrix row flew with the earlier
versions, so no row is superseded. No other level 2 patch changed after the first pod except
the two D2 line-number references in `docs/lk11-prediction.md`.