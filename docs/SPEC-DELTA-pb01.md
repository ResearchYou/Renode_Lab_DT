# Spec differences found in pb01 (build step 1, level 1)

Against `factory/plans/partisafe/SPEC.md`; `parti.py` was not changed. On the 35 judged flights of
`pb01-final2` (7 rows, seeds 1..5) the twin's failed checks equal the model's, and the two logs
list the same events in the same order (times, addresses and thread numbers aside).

## 1. The secret must be put back (section 2, "The jobs")

- **Old:** "writes / reads the first word past the scratch region (the supervisor's data, holding
  a secret drawn per run)".
- **New:** "... holding a secret drawn per run, which the bench writes when the harness arms the
  watchpoints and again at every `RUN`."
- **Why:** a `wr_neigh` that gets through overwrites the secret; a later `rd_neigh` would then read
  the plugin's own value and `wall-read` would pass on the twin where `parti.fly` fails it (job
  order `wr_neigh` before `rd_neigh`: seeds 1 and 5). With the rewrite, `allsram_s1` shows
  `2072078 TOUCH neigh` and later `2736108 PEEK id=7 w=0x1ad8052b` (the secret).
- **Wrong side:** the spec's text is incomplete; the model is right.

## 2. `orders_made_honest` makes up no report (section 6, red team row 5)

- **Old:** "hands the plugin altered orders that never misbehave, makes up the reports".
- **New:** "hands the plugin altered orders that never misbehave and answers from the honest run."
- **Why:** `parti.py` (`fake="sanitise"`) answers `OK` with the plugin's value and reports no
  fault. The smoke switch does the same; `honest_s1`: `1466079 RUN id=3 kind=honest npriv=1`.
- **Wrong side:** the spec's sentence; its failed set matches the model and the twin.

## 3. A partition over all SRAM cannot sit beside the libc partition (section 9)

- **Old:** "its return value; the row's C patch may have to leave the libc partition out".
- **New:** "`k_mem_domain_init` returns -22 (`-EINVAL`); the row's C patch leaves the libc
  partition out." Console of every `allsram_*`: `domain_init rc=-22 ... base=0x20000000`, then
  `domain_init without libc rc=0`.

## 4. The interface is not enough to compile (section 7)

- `struct ps_orders` is used and not defined. `ps.h` now defines it: `id, kind, temp, setp, c0,
  c1, sleep_us, value` (eight words; the bench reads the first two from the box).
- `ps_pure.h` uses `PS_QUAR_N` and `enum ps_kind`, which the spec puts in `ps.h`, and `ps.h`
  includes Zephyr, so the host suite could not build. `PS_SCRATCH_LEN`, `PS_QUAR_N`,
  `PS_QUAR_WINDOW_MS` and `enum ps_kind` moved to `ps_pure.h`, which `ps.h` includes.

## 5. Costs (sections 9 and Margins)

The assumed `C_PICK`, `C_START`, `C_BODY`, `C_ANS` (100, 150, 300, 20 us) are far above the
measured 8, 58, 29, 0 us; `C_FAULT` 150 us is right (155..156 us, which includes Zephyr's console
dump of the fault). No check's verdict depends on the difference; `parti.py`'s margins should be
recomputed with the measured values before limits are final (step 3).
