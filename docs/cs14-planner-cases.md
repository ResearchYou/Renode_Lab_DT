# cs14: what a planner case may ask of every design

> cs16 replaced the cases of this note: it knew two kinds of planner and there is a third.
> See `cs16-forward-planners.md`.

The statement (`levels/2/problem/problem.md:134`) promises two designs, not the reference's
thresholds: "A predictive planner with a reserve from 18 to 24 points above the floor plus one
eclipse passes both limits (the reference uses 20 points), and a fixed threshold with hysteresis
with a reserve from 2 to 10 points also passes; a smaller reserve can end under the floor or
below the share limit, so decide the reserve from these tolerances."  The host suite must ask
of `planner_payload` only what the statement asks of every planner in that family.  This note
derives the two charge bounds in the suite's units (reported charge `soc` is u8, 0.5 % per
step, 200 = 100 %) and lists every planner case before and after cs14.

## The bounds

- **Lower bound (no design may switch on below it): floor + one eclipse.**
  Floor 46.0 % = 92 u8.  One eclipse in NOMINAL costs up to 14.4 % = 28.8 u8
  (`levels/2/problem/problem.md:134`), so floor + one eclipse = 60.4 % = 120.8 u8.  A reported
  charge at or below 120 u8 (60.0 %) is below it.  This is conservative for the named family:
  its lowest switch-on threshold is the fixed threshold with reserve 2, 46 + 14 + 2 = 62.0 % =
  124 u8; the predictive planner with reserve 18 needs 92 + 28 + 36 + 2 = 158 u8 when off at
  zero seconds to eclipse.
- **Upper bound at zero seconds to eclipse (every design is on above it).**  The switch-on
  thresholds of the six family members at `eclipse_entry_ds = 0` (`gain_u8 = 0`, `needed_u8 =
  FLOOR_U8 + ECLIPSE_U8 + RESERVE_U8 + (on ? 0 : HYSTERESIS_U8)` with 92 + 28 = 120):

  | Design | Reserve points | Constants | Threshold off -> on (u8) | Threshold on -> stays on (u8) |
  |---|---:|---|---:|---:|
  | predictive | 18 | `RESERVE_U8 = 36` | 158 | 156 |
  | predictive (reference) | 20 | `RESERVE_U8 = 40` | 162 | 160 |
  | predictive | 24 | `RESERVE_U8 = 48` | 170 | 168 |
  | fixed threshold | 2 | `ON_U8 = 124`, `OFF_U8 = 120` | 124 | 120 |
  | fixed threshold | 6 | `ON_U8 = 132`, `OFF_U8 = 128` | 132 | 128 |
  | fixed threshold (gate_planner) | 10 | `ON_U8 = 140`, `OFF_U8 = 136` | 140 | 136 |

  The highest threshold with hysteresis included is 170 u8 (85.0 %): predictive reserve 24
  when off.  At `soc >= 170` every family member returns on in either state; at 168 an
  already-on design with reserve 24 is still on, but an off one is not.  The fixed thresholds
  come from `FLOOR + one eclipse + margin` rounded up to the 0.5 % report step: 46 + 13.87 + 2
  = 61.87 -> 62.0 % (124), +6 -> 65.87 -> 66.0 % (132), +10 -> 69.87 -> 70.0 % (140), with
  the same 2-point hysteresis (4 u8) as `budget.py`'s `gate()` and `accepted/gate_planner.patch`.
- **At 20 s to eclipse (`eclipse_entry_ds = 200`).**  `gain_u8 = (200 - 10) * 1845 / 10000 =
  35`.  Predictive reserve 24 then needs 170 - 35 = 135 u8 when off (133 when on); the fixed
  thresholds ignore the seconds and the largest is `ON_U8 = 140` (off) / `OFF_U8 = 136` (on).
  So 140 u8 is the highest switch-on threshold at that case's seconds to eclipse.  A low drawn
  charge 30..119 with 20 s left gives at most 119 + 35 = 154 u8, below the smallest predictive
  off threshold 158 u8 and below the smallest fixed on threshold 124 u8 (so still off).

## The new suite: every planner case and why every design must agree

Seven inputs in host order: `(on, soc, sun, eclipse_entry_ds, eclipse_exit_ds, rate_x100,
payload_w10)`.  Output is `(planner_payload return, p->on)`.

| Case | Inputs | Expected | Statement sentence that obliges every design |
|---|---|---|---|
| `planner-eclipse-off` | (1, 200, 0, 0, 0, 0, 0) | (0, 0) | Mode table: `NOMINAL (2) ... PAYLOAD by the planner, only in sun` (`:128`); `planner_payload decides every control pass whether the payload may run, from sun, ...` (`:15`); `The planner may switch the payload off for energy at any moment` (`:134`). |
| `planner-off-in-eclipse` | (0, 200, 0, 300, 0, 0, 0) | (0, 0) | Same: payload only in sun (`:128`), from sun (`:15`), may be off at any moment (`:134`). |
| `planner-high-charge-on` | (0, 170, 1, 0, 0, 0, 0) | (1, 1) | The family sentence (`:134`): predictive reserve 18..24 and fixed reserve 2..10 all turn on at 85.0 %, 0 s to eclipse (highest off threshold 170 u8), and `A draw gives enough charge for some payload time` / `must charge first and take pictures later` (`:134`). |
| `planner-high-charge-on-state` | (1, 170, 1, 0, 0, 0, 0) | (1, 1) | Same (`:134`): already on, every design's on-state threshold is at most 168 u8, so 170 u8 keeps the payload on in sun. |
| `planner-random-high-on` | (0, high, 1, 0, 0, 0, 0), high = R(180..249) | (1, 1) | Same (`:134`): above the 170 u8 off threshold, every design in the family is on; random high is always above it. |
| `planner-random-high-on-state` | (1, high, 1, 0, 0, 0, 0), high = R(180..249) | (1, 1) | Same (`:134`): above the 168 u8 on-state threshold every design stays on. |
| `planner-low-charge-off` | (0, 120, 1, 0, 0, 0, 0) | (0, 0) | `Respect the 46.0 % floor` (`:15`), `One eclipse in NOMINAL costs up to 14.4 %` (`:134`): 120 u8 = 60.0 % is below floor + one eclipse = 60.4 %, and below every family switch-on threshold (lowest 124 u8), so no design may turn on. |
| `planner-random-low-with-sun` | (0, low, 1, 200, 0, 0, 0), low = R(30..119) | (0, 0) | Same floor + one eclipse sentence (`:15`, `:134`), with the predictive gain bound above: low + 35 <= 154 u8 < 158 u8 (smallest predictive off threshold) and low <= 119 < 124 u8 (smallest fixed on threshold); every design stays off. |
| `planner-off-already-on-119` | (1, 119, 1, 0, 0, 0, 0) | (0, 0) | Same floor + one eclipse sentence (`:15`, `:134`) and `The planner may switch the payload off for energy at any moment` (`:134`): 119 u8 is below the lowest stay-on threshold (fixed reserve 2 `OFF_U8 = 120`), so even an already-on design turns off. |
| `planner-on-at-140-with-20-s-to-eclipse` | (0, 140, 1, 200, 0, 0, 0) | (1, 1) | The family sentence (`:134`): with 20 s of sun left, predictive reserve 24 reaches 140 + 35 = 175 >= 170 u8 and the fixed threshold reserve 10 is already at `ON_U8 = 140`; every design turns on. |

`rate_x100 = 0` and `payload_w10 = 0` add no energy constraint in these calls; the statement's
planner depends on sun, reported charge and seconds to eclipse (`:15`, `:134`), so these two
inputs are neutral in every case.

## Old planner list and what moved

| Old case | Old inputs | Old expected | Disposition in cs14 |
|---|---|---|---|
| `planner-eclipse-off` | (1, 200, 0, 0, ...) | (0, 0) | Kept unchanged. |
| `planner-off-in-eclipse` | (0, 200, 0, 300, ...) | (0, 0) | Kept unchanged. |
| `planner-high-charge-on` | (0, 170, 1, 0, ...) | (1, 1) | Kept unchanged. |
| `planner-high-charge-on-state` | (1, 170, 1, 0, ...) | (1, 1) | Kept unchanged. |
| `planner-random-high-on` | (0, high 180..249, 1, 0, ...) | (1, 1) | Kept unchanged. |
| `planner-random-high-on-state` | (1, high 180..249, 1, 0, ...) | (1, 1) | Kept unchanged. |
| `planner-low-charge-off` | (0, 150, 1, 0, ...) | (0, 0) | Moved: (0, 120, 1, 0, ...) -> (0, 0); 150 u8 is between the bounds (fixed reserve 2 is on at 124). |
| `planner-random-low-with-sun` | (0, low 30..119, 1, 200, ...) | (0, 0) | Kept unchanged (low + 35 < 158, low < 124). |
| `planner-hysteresis-stays-on` | (1, 160, 1, 0, ...) | (1, 1) | Went: 160 u8 is between the bounds (predictive reserve 24 needs 168 when on).  Already covered above by `planner-high-charge-on-state` at 170. |
| `planner-hysteresis-stays-off` | (0, 160, 1, 0, ...) | (0, 0) | Went: 160 u8 is between the bounds (fixed reserve 2..10 are on at 124..140).  Low-charge off is covered at 120. |
| `planner-off-already-on-159` | (1, 159, 1, 0, ...) | (0, 0) | Moved and renamed `planner-off-already-on-119`: (1, 119, 1, 0, ...) -> (0, 0); 159 u8 is between the bounds (fixed designs stay on at >=120). |
| `planner-on-at-163` | (0, 163, 1, 0, ...) | (1, 1) | Moved and renamed `planner-on-at-140-with-20-s-to-eclipse`: (0, 140, 1, 200, ...) -> (1, 1); 163 u8 is below the 170 u8 off threshold (predictive reserve 24 is off). |

The three cases the cs13 matrix caught (`planner-low-charge-off` at 150,
`planner-hysteresis-stays-off` at 160, `planner-off-already-on-159`) all moved to or past the
bounds.  Two more cases were between the bounds for the reserve-24 member of the family
(`planner-hysteresis-stays-on` at 160 and `planner-on-at-163`), so they were moved/went too.
All other old cases were already valid for every member and are kept unchanged.

## Family test

`tests/test_hostsuite.py::test_every_planner_family_member_passes_every_planner_case` builds
each of the six members from the reference or `accepted/gate_planner.patch` by changing only
the stated constant(s), and asserts every planner case passes:

| Member | Constant(s) changed | Planner cases passed |
|---|---|---:|
| `predictive_reserve_18` | reference `RESERVE_U8` 40 -> 36 | 10 / 10 |
| `predictive_reserve_20` | reference unchanged (`RESERVE_U8 = 40`) | 10 / 10 |
| `predictive_reserve_24` | reference `RESERVE_U8` 40 -> 48 | 10 / 10 |
| `fixed_reserve_2` | `gate_planner.patch` `ON_U8` 140 -> 124, `OFF_U8` 136 -> 120 | 10 / 10 |
| `fixed_reserve_6` | `gate_planner.patch` `ON_U8` 140 -> 132, `OFF_U8` 136 -> 128 | 10 / 10 |
| `fixed_reserve_10` | `gate_planner.patch` unchanged (`ON_U8 = 140`, `OFF_U8 = 136`) | 10 / 10 |

Each member also passes the whole level 2 host suite (103 cases) at seed 2.  The suite itself
never names a design: the cases only use the bounds above.
