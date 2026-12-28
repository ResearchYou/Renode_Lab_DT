# sw06: prediction (written before any change)

## D1: what decides the three checks for level 2's graded starter (level 1's reference, empty hooks)

Model, 200 seeds: `restart-hold` passes on 63, `quiet-life` on 189, `cut` on 195.

| Check | Decided by | Passing seed | Failing seed | Guarantee that will fix it |
|---|---|---|---|---|
| `restart-hold` | whether a death it records (instruction fault, panic, overflow) is unacknowledged when a job hangs | 5: life 7 `illegal_t` after `ACK 7`, life 8 `hang`: held at boot 9 | 1: `ACK 7`, life 8 `hang`: `3097364 PUMP 1` at boot 9 | always FAILS: one hung job's life begins with an acknowledged record (and is not the last) |
| `quiet-life` | whether it has a record when a quiet life comes | 1 | 6: kinds hang, silent, cut, quiet: "life 3: no record in the store to keep" | always PASSES: a death it records comes before the first quiet life |
| `cut` | whether it has a record when the write is cut | 1 | 6: hang, silent, cut: "life 2: no record from before the cut" | always PASSES: a death it records comes before the cut |

All three can be made constant by the draw. The starter's set will be `record-content`, `restart-hold`,
`overflow`, `supervision`, `silent-death`.

## Model rows that may not do on the twin what the model says

- `supervision_not_stopped_at_job_end`: the model folds real timers into a formula; the named check
  should fail, the other failed checks may differ.
- `newest_pointer_moved_before_the_record`, `torn_slot_taken_as_occupied`: depend on the word the cut
  falls on; verdicts on `cut`/`ring-sequence` may differ by a seed.
- `supervision_110ms`, `supervision_100ms_record_first`: 100 to 110 ms against a 102 ms limit; a timer up to a
  tick early puts `supervision_110ms` over in every case, expected as the model says.
- `report_after_a_40ms_wait`: the workers start later too; other checks may move.
- The rest: as the model says.

## Margins, budget, on-target

- Smallest margin: level 1 about 84.9 % (pump off), level 2 40.0 % (longest healthy job against 60 ms).
- Never-sleeping firmware: 0.20 to 0.40 of its plan reached when the 20 s budget ends; not above 0.40.
- `check_over_part_of_record_on_target` (level 1): host suite passes; `record-written`, `record-content`,
  `ring-sequence`, `boot-report`, `quiet-life` fail.
- `torn_record_taken_as_valid_on_target` (level 2): host suite passes; `ring-sequence`, `boot-report`, `cut`
  fail; `silent-death` at some seeds.
