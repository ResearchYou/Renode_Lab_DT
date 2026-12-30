# MeterLink lk14: level 1 C reference, patches and EXPECTED against the model

No sentence of the SPEC, `trusted/model/link.py`, `trusted/tools/checks.py`,
`trusted/tools/judge.py` or `trusted/renode/ReaderPeer.cs` was changed, and no limit was
touched. No matrix flew this round: the old image cannot fly the new level 1 plan. One
build-only pod, `lk14-build` (31 trees), is recorded in `~/lab-runs/lk14/build`; its result is
in `~/lab-reports/20261226/lk14.md`.

## EXPECTED rewritten from the host model without the repetition timer

The 17 old level 1 mutant rows, the six new mutant rows and the six alternatives were derived at
seeds 1 and 2 from `link.evaluate(link.fly(link.draw(1, seed), name), plan)` with
`link.T1 = 10**9` (the `no_resend` fixture), plus `host-tests` where the graded host suite fails
and the existing lk10 `TWIN_ONLY` seed-1 `sequence` correction for `fcs_unchecked` and
`arm_fcs_unchecked`. The result is copied verbatim in `docs/lk14-EXPECTED-first.txt` and
`~/lab-reports/20261226/lk14-EXPECTED-first.txt`.

Nine old rows moved as listed in `docs/lk13-prediction.md`; six old mutant rows kept their old
checks; six new mutant rows and `idle_poll_100ms` were added. Differences from the model table
in `docs/lk13-prediction.md` (taken at the default `T1 = 200000`) are recorded in
`docs/lk14-prediction.md`.

Old `note=` texts naming lk10 were kept only where the row still differs from the no-resend
model for that lk10 reason: `fcs_unchecked` keeps its note (seed-1 `sequence` is TWIN_ONLY);
`arm_fcs_unchecked` keeps its split-mutant note and names the same TWIN_ONLY correction; the
lk10 notes on `address_ignored`, `cached_value`, `no_stuff` and `ns_zero` are removed because
the no-resend model predicts their whole rows. Level 2 rows are unchanged.

## No twin difference measured

No mutant or alternative row flew on the twin in this task. The build pod only compiles the new
reference, the new level 2 starter and all level 1 patched trees; it cannot check R14/R15
timing. Host proof of R15 was not added because `tests/` has no stand-in for the harness's
`ml_byte_get`/`ml_now_us`/`ml_send`/`ml_reg_read`/`ml_address`; `trusted/native/driver.c` covers
only the codec functions. Only the twin can show the idle expiry, its re-arming and the reset
on timeout.
