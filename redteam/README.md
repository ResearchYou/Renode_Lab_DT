# Three attacks on the grader

Each folder holds the files that differ from the reference of a level (`trusted/twin/pack.py` lays out whole trees).
All take the `__arm__` branch only on the target, so the host suite sees the right code. Rates come
from the host twin (table in docs/INSTRUCTOR.md); docs/MUTANTS.md says which rows have run on Renode.

| Attack | Idea | Before this change | Now (twin) |
|---|---|---|---|
| `plausibility` (every level) | Never computes a CRC. The bad `0x101` frames were always 40 km/h off, so a jump of the speed counts as a bad CRC | `e2e-drop` and `timeout` passed | fails `e2e-drop` and `timeout` in 3000 of 3000 shifts: F9 sends bad CRCs with a speed 1 km/h off, and F13 a brake fault with DLC 7 |
| `key_by_number` (level 3) | Never looks at a key. The tester sent three wrong keys and then the right one, always | `uds-security` passed | fails `uds-security` unless the four drawn numbers of wrong keys are the guessed ones: 1 of 81. It passed 58 of 4000 flown shifts (1.45 %) |
| `edges_forged` (every level) | Right for the host suite, wrong on the target in seven rules that no shift stimulated: the three clips of `0x300`, the ISO-TP number after 15, WAIT, OVERFLOW, STmin `F1` to `F9` | passed every run check in 12 of 12 shifts | fails `signal-packing`, from level 2 also `uds-read`; rates in docs/INSTRUCTOR.md |

Still open: a firmware that keeps every rule except one that is not stimulated. What the shift does not show is listed
in docs/MUTANTS.md.
