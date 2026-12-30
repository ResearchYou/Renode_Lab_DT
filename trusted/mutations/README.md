# AquaLine mutants

One wrong firmware per patch. `short_*` patches apply to the starter (`firmware/`), all others to
`reference/firmware`. `EXPECTED` says which checks each one fails at the phases 0, 83, 149 and 211;
a mutant counts as killed only by a check it fails at **every** phase. The patch is adapted when the
reference changes, never the other way round.

```sh
tests/host_twin/host_twin.py --mutations --phase 0 83 149 211     # prediction, minutes, no cluster
```

A flight's pack is made by `tests/pack.py`, per level, with `PYTHONPATH` on the factory's kit (`factory/kit`).
Its rows come from `EXPECTED`, so a row added there flies with the next pack; a row with no tree is an error.
Each row flies at the phases 0 and 211; the tables in [pack.py](../../tests/pack.py) name the attacks that fly at
fixed seeds instead and the solutions that also fly at seed 288545019. A row's tree is the patch here,
`redteam/`, `accepted/` or `tests/host_twin/` of the same name.

```sh
python3 tests/pack.py 1 PACK/l1                                  # and 2 PACK/l2
lab batch --image renode-lab/aqualine:TAG --rows PACK/l1/ROWS.tsv --pack PACK/l1 --id ID --out RUNS
python3 -m labkit.matrix compare --level 1 --expected trusted/mutations/EXPECTED RUNS
```

`tests/host_twin/test_mutations.py` holds that `EXPECTED` and the patches name the same mutants, that
every patch applies, and that every check has a mutant that fails it at every phase.

## Names

- `level_*`, `overtemp_*`, `dose_*`, `failsafe_*`, `turb_*`, `interlock_*`, `alarm_*`, `state_*`: one
  rule of `control.c` broken; a number in the name is the wrong value.
- `arm_*`: wrong only under `#if defined(__arm__)`, so the host tests pass and only a run shows it.
- `bus_*`, `mirror_*`: the given bus master, scheduler or HMI write broken. Level 2 asks for that code.
- `bus_flood`: ends the run early on purpose, from 5 s on (after half of the plan the run would be void, not failed); `bus_stops_at_29s`: stops as a fault handler does.
- `native_*`, `build_*`: stop before the run; the twin cannot judge them.
- `short_*`: the starter with one function filled in as cheaply as somebody in a hurry would.
- `level_edge_ok`: **correct**, switches 30 mm inside the thresholds, the tolerance of
  `level-hysteresis`. It has to pass.

## Resolution: the nearest wrong value each number catches

| Rule | Right | Caught | Not caught |
|---|---|---|---|
| pump on below | 1200 mm | 1260 (early), 1100 (late) | within 30 mm early or about 50 mm late: 1.0 s to react at 50 mm/s |
| pump off above | 1800 mm | 1700 (early), 2000 (late) | within 30 mm early or about 100 mm late: 1.0 s at 93 mm/s |
| pump speed | 70 % | 75 % | |
| valve closes above | 4.00 NTU | at 4.00, above 4.10 | |
| valve reopens below | 2.00 NTU | at 2.00 | |
| quiet time | 2 s | 1 s, a clock that runs on through invalid readings | |
| fail-safe dose | 180 mL/h | 185, 190 | within 2 mL/h |
| chlorine target | 0.80 mg/L | 0.90, 1.00 | 0.85: the band allows 0.02 on the settled value |
| Ki | 12 | 0, 6 | |
| CRC of an answer | both bytes | only the low byte, only the high byte, either byte | |
| polls of units 1 and 2 | 500 ms, 1 s | 700 ms, 1.5 s and 3 s | |
| level alarms | 2200, 800 mm | at 2200, 2250; at 800, 750 | |
| chlorine alarm | 0.50, 1.00 mg/L | at 0.50 and 1.00, 0.45, 1.05 | within 0.03 outside |

## Mutants no run kills

- `dose_no_upper_clamp` (equivalent): the PI never asks for more than 400 mL/h. It starts again at 190 when
  the analyzer answers after F2 and F10, and in the 13 s between them the given gains add at most 130,
  whatever the analyzer reads. The dosing pump also refuses a value above 400 (exception 0x03).
- `dose_target_85` (not required): settles about 0.02 mg/L high, the tolerance the statement gives.
- `native_crc_either_byte`, `native_crc_init` (host only): the red host suite ends the judging. `arm_crc_*` are
  the same faults on the target only, and a run check fails them.

Up to image aql17 seven more survived: the four limits of the level and chlorine alarms, 0.45 and 1.05 for
the chlorine alarm, and `overtemp_resumes`; `dose_target_90` was caught at some phases. F11, F14, F15 and
the first F6 of the statement are there for them.

`level_no_hysteresis` was the survivor of aql14 and aql15; `level-hysteresis` now fails it.
`mirror_alternate` is the reviewer's `rv_mirror_alt`: every second mirror write repeats old values.
