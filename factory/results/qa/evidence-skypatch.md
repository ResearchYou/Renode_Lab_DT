# Evidence audit: skypatch

Validator `758dc89` over the logs of `sp11-ref-c97b`: 11 checks judged, 11 pass before any change.

| Change | Applied | Noticed | Not noticed |
|---|---|---|---|
| silence (events the participant causes) | 12 | 7 | 5 |
| gap (events the participant causes) | 51 | 2 | 49 |
| thin (events the participant causes) | 9 | 0 | 9 |
| freeze (events the participant causes) | 20 | 6 | 14 |

## Not noticed by any check

| Change | Event | Where | Lines | Checks that read it and allow it |
|---|---|---|---|---|
| silence | `gw rx GET st2` | whole run | 273 | airtime |
| silence | `gw rx GET st3` | whole run | 161 | airtime |
| silence | `gw rx RESULT st2` | whole run | 4 | airtime |
| silence | `gw rx RESULT st3` | whole run | 3 | airtime |
| silence | `gw rx RESULT st1` | whole run | 2 | airtime |
| thin | `gw rx GET st2` | one in three kept | 182 | airtime |
| thin | `gw rx GET st1` | one in three kept | 107 | airtime |
| thin | `gw rx GET st3` | one in three kept | 107 | airtime |
| thin | `gw rx HELLO st1` | one in three kept | 24 | airtime |
| thin | `gw rx HELLO st3` | one in three kept | 22 | airtime |
| thin | `gw rx HELLO st2` | one in three kept | 18 | airtime |
| thin | `gw rx RESULT st2` | one in three kept | 2 | airtime |
| thin | `gw rx RESULT st3` | one in three kept | 2 | airtime |
| thin | `gw rx RESULT st1` | one in three kept | 1 | airtime |
| gap | `gw rx GET st1` | 5 of 6 windows: 0.0..10.1, 10.1..20.2, 20.2..30.3, 30.3..40.4, 40.4..50.5 | 159 | airtime |
| gap | `gw rx HELLO st1` | every one of 10 windows | 37 | airtime |
| gap | `gw rx HELLO st3` | every one of 10 windows | 33 | airtime |
| gap | `gw rx HELLO st2` | 9 of 10 windows: 0.0..10.1, 10.1..20.2, 20.2..30.3, 30.3..40.4, 40.4..50.5, 50.5..60.6, 60.6..70.7, 70.7..80.8, 80.8..90.9 | 23 | airtime |
| freeze | `gw rx GET st2` | id | 71 | none |
| freeze | `gw rx GET st2` | off | 270 | none |
| freeze | `gw rx GET st3` | id | 3 | none |
| freeze | `gw rx GET st3` | off | 159 | none |
| freeze | `gw rx HELLO st1` | counter | 18 | none |
| freeze | `gw rx HELLO st1` | slot | 18 | none |
| freeze | `gw rx HELLO st3` | counter | 18 | none |
| freeze | `gw rx HELLO st2` | counter | 10 | none |
| freeze | `gw rx RESULT st2` | code | 3 | none |
| freeze | `gw rx RESULT st2` | id | 2 | none |
| freeze | `gw rx RESULT st3` | code | 2 | none |
| freeze | `gw rx RESULT st3` | id | 2 | none |
| freeze | `gw rx RESULT st1` | code | 1 | none |
| freeze | `gw rx RESULT st1` | id | 1 | none |

## The run stops early

| Kept | Checks that still pass |
|---|---|
| 0% (0.0 s) | erase-discipline |
| 25% (25.3 s) | forged-rejected, erase-discipline, airtime |
| 50% (50.5 s) | forged-rejected, erase-discipline, airtime |
| 75% (75.8 s) | all-updated, resume-after-cut, commit-cut, trial-cut, forged-rejected, downgrade-rejected, truncated-rejected, erase-discipline, airtime |
| 90% (90.9 s) | all-updated, resume-after-cut, commit-cut, trial-cut, forged-rejected, downgrade-rejected, truncated-rejected, erase-discipline, airtime, no-halt |
| 97% (98.0 s) | all-updated, resume-after-cut, commit-cut, trial-cut, forged-rejected, downgrade-rejected, truncated-rejected, erase-discipline, airtime, no-halt |

## The participant's console is empty

- `n0.log`: moves erase-discipline, resume-after-cut: that evidence can be forged
- `n1.log`: moves erase-discipline, rollback, trial-cut: that evidence can be forged
- `n2.log`: moves commit-cut, erase-discipline: that evidence can be forged

## Which check rests on which event

A check rests on an event when removing the event moves its verdict.

| Event | Lines | Participant | Checks that move |
|---|---|---|---|
| `gw rx GET st2` | 273 | yes | none |
| `gw rx GET st1` | 161 | yes | resume-after-cut |
| `gw rx GET st3` | 161 | yes | none |
| `gw tx DATA st2` | 144 |  | none |
| `gw tx DATA st1` | 75 |  | none |
| `RAID t= tx DATA st= id= off= len= tag=` | 74 |  | none |
| `gw tx DATA st3` | 73 |  | none |
| `gw tx STATUS st` | 61 |  | all-updated |
| `gw rx HELLO st1` | 37 | yes | all-updated, no-halt |
| `gw rx HELLO st3` | 33 | yes | all-updated, no-halt |
| `gw rx HELLO st2` | 28 | yes | all-updated, no-halt, rollback |
| `gw tx OFFER st2` | 20 |  | airtime, forged-rejected, rollback |
| `gw tx OFFER st1` | 14 |  | airtime, resume-after-cut |
| `gw tx OFFER st3` | 13 |  | airtime |
| `FLASH` | 12 |  | commit-cut, downgrade-rejected, truncated-rejected |
| `gw rx RESULT st2` | 4 | yes | none |
| `RAID t= tx OFFER st= ver= counter= size= slot= id= tag=` | 4 |  | downgrade-rejected |
| `gw rx RESULT st3` | 3 | yes | none |
| `RAID t= rx RESULT st= id= code=` | 3 |  | none |
| `*** Booting Zephyr OS build v4.#.# ***` | 14 |  | none |
| `GW t= STATUS_HOLD st= ms=` | 2 |  | none |
| `gw rx RESULT st1` | 2 | yes | none |
| `GW t= STATUS_RESUME st=` | 2 |  | none |
| `DRV t= CUT st= reason=` | 2 |  | commit-cut, trial-cut |
| `gw rx CONFIRMED st3` | 1 | yes | all-updated |
| `gw rx CONFIRMED st1` | 1 | yes | all-updated |
| `gw rx CONFIRMED st2` | 1 | yes | all-updated, trial-cut |
| `RAID t= BOOT role= forged= trunc= v0=` | 1 |  | none |
| `RAID t= trigger forged st= id= size=` | 1 |  | none |
| `RAID t= rx RESULT st= id= code= (forged rejected)` | 1 |  | none |
| `RAID t= trigger downgrade st= id= counter=` | 1 |  | none |
| `RAID t= trigger truncated st= id= size=` | 1 |  | none |
| `RAID t= rx RESULT st= id= code= (truncated rejected)` | 1 |  | none |
| `DRV t= CUT st= reason= off=` | 1 |  | resume-after-cut |
