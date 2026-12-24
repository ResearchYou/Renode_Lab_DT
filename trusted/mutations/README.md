# AquaLine mutants

One wrong firmware per patch. `short_*` patches apply to the starter (`firmware/`), all others to
`reference/firmware`. `EXPECTED` says which checks each one fails at the phases 0, 83, 149 and 211;
a mutant counts as killed only by a check it fails at **every** phase. The patch is adapted when the
reference changes, never the other way round.

```sh
tests/host_twin/host_twin.py --mutations --phase 0 83 149 211     # prediction, minutes, no cluster
```

The matrix on the cluster, with `PYTHONPATH` on the factory's kit (`factory/kit`):

```sh
python3 -m labkit.matrix prepare --reference reference/firmware --base 'short_*=firmware' \
    --tree starter=firmware --patches trusted/mutations --setting p0:AQL_PHASE_MS=0 \
    --setting p83:AQL_PHASE_MS=83 --setting p149:AQL_PHASE_MS=149 --setting p211:AQL_PHASE_MS=211 --out PACK
lab batch --image renode-lab/aqualine:aql16 --rows PACK/ROWS.tsv --pack PACK --id aql16-mx --out RUNS
python3 -m labkit.matrix compare --expected trusted/mutations/EXPECTED RUNS
```

`tests/host_twin/test_mutations.py` holds that `EXPECTED` and the patches name the same mutants, that
every patch applies, and that every check has a mutant that fails it at every phase.

## Names

- `level_*`, `overtemp_*`, `dose_*`, `failsafe_*`, `turb_*`, `interlock_*`, `alarm_*`, `state_*`: one
  rule of `control.c` broken; a number in the name is the wrong value.
- `arm_*`: wrong only under `#if defined(__arm__)`, so the host tests pass and only a run shows it.
- `bus_*`, `mirror_*`: the given bus master, scheduler or HMI write broken. Level 2 asks for that code.
- `bus_flood`: ends the run early on purpose; `bus_stops_at_29s`: stops as a fault handler does.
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
| chlorine target | 0.80 mg/L | 1.00; 0.90 at one phase of four | 0.85: the band allows 0.03 on the settled value |
| Ki | 12 | 0, 6 | |
| CRC of an answer | both bytes | only the low byte, only the high byte, either byte | |
| polls of units 1 and 2 | 500 ms, 1 s | 700 ms, 1.5 s and 3 s | |
| level alarms | 2200, 800 mm | 2250, 750 | 2200 and 800 themselves |
| chlorine alarm | 0.50, 1.00 mg/L | bit never set | 0.45, 1.05, and the limits themselves |

## Survivors, and what would catch them

- `alarm_high_at_2200`, `alarm_low_at_800`, `alarm_cl_at_the_edges`: `>=` for `>`. The run never holds
  exactly 2200, 800, 50 or 100. The host sample tests are the place for it.
- `alarm_cl_below_45`, `alarm_cl_above_105`: a report of 0.47 and of 1.03 mg/L, 1.5 s each, would
  catch them. Left out: it would push the dose about while `chlorine-band` settles.
- `dose_no_upper_clamp`: the PI never asks for more than 400 mL/h in 30 s. The range is held by the
  dosing pump, which refuses a value above 400 (exception 0x03).
- `dose_target_85`: settles 0.02 to 0.03 mg/L high, inside the tolerance the statement gives.
- `overtemp_resumes`: runs the pump again when the fault clears, between the thresholds. When the
  first fault ends the level is below 1200 mm, so a correct pump starts too; the second fault lasts
  to the end of the run. A third fault at a level of 1400 to 1700 mm would catch it.

`dose_target_90` is caught at some phases only: it settles just at the edge of the tolerance.
`level_no_hysteresis` was the survivor of aql14 and aql15; `level-hysteresis` now fails it.
`mirror_alternate` is the reviewer's `rv_mirror_alt`: every second mirror write repeats old values.
