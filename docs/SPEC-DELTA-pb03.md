# Spec differences found in pb03 (build step 2, without `grade.py`)

Against `factory/plans/partisafe/SPEC.md`. No limit, check or model logic was changed.

## 1. The plans' virtual time is wider than the table (section 4)

- **Table:** level 1 6.1 to 6.5 s, level 2 22.6 to 23.7 s.
- **Drawn (`end`, seeds 1..1000):** 6.1 to 6.6 s and 22.1 to 24.0 s. Seeds 50001..51000: 6.1 to
  6.6 s and 22.3 to 24.1 s. Outside the table: 5 of 2000 plans at level 1, 113 of 2000 at level 2.
- Every other row of the table holds on seeds 1..1000 ([test_plan_range.py](../tests/test_plan_range.py)).
- **Wrong side:** the table. **Decided:** it now says 6.1 to 6.6 s and 22.1 to 24.1 s. No verdict
  depends on it; step 4's budget must use the drawn ends.

## 2. The smoke's `ps_pure.c` quarantines at level 1 (section 7)

- **Table:** `ps_after_fault` at level 1 is "always a wait of 0..100 ms, however many faults".
- **Smoke:** `trusted/smoke/smoke/ps_pure.c` returned `PS_QUARANTINE` at the third fault in a
  second at both levels, so the host suite and the sample suite rejected it at level 1 (fault
  cases only). It passed level 2.
- It did not show on a flight: level 1's faulting jobs are 605 to 705 ms apart, so three of them
  never fit in 1000 ms.
- **Wrong side:** the smoke file (older than the table). **Decided:** corrected; it passes both
  levels. The statement of level 1 must say that this level never quarantines.

## 3. "3 (+1 in group A)" range jobs (section 4)

The model draws 3 range jobs in all, one of them group A's (44 jobs = 16 faulting, 22 honest,
3 range, 2 toctou, 1 release). The cell read as 4. **Decided:** "3 (one of them in group A)".

## Left open by the table of corners

A kept range that ends exactly at 2^32: on the target `base + size` is 0. The table excludes only
regions that end *past* 2^32, and only for legality. The host suite cannot ask it: `uintptr_t` is
64 bits there, so the wrap does not happen. `right_count.c` and `right_expire.c` are right on the
target as well; the other accepted designs and the smoke file add the two and are not.
**Decided:** the table lists it as not judged; no kept range of the image ends there.
