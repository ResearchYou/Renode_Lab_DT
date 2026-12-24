# Evidence audit: voltchain

Validator `4af235c` over the logs of `p35000`: 15 checks judged, 15 pass before any change.

| Change | Applied | Noticed | Not noticed |
|---|---|---|---|
| silence (events the participant causes) | 14 | 7 | 7 |
| gap (events the participant causes) | 84 | 28 | 56 |
| thin (events the participant causes) | 14 | 4 | 10 |
| freeze (events the participant causes) | 9 | 0 | 9 |

## Not noticed by any check

| Change | Event | Where | Lines | Checks that read it and allow it |
|---|---|---|---|---|
| silence | `chain request cmd=20` | whole run | 16412 | none |
| silence | `LIMITS dis= chg=` | whole run | 810 | none |
| silence | `STATUS soc= min= max= t= flags=` | whole run | 400 | none |
| silence | `BALANCE state= masks= # # #` | whole run | 248 | none |
| silence | `pdu link from BMU cmd=13` | whole run | 11 | none |
| silence | `pdu link from BMU cmd=10` | whole run | 6 | none |
| silence | `CONT state= bus=` | whole run | 6 | none |
| thin | `chain request cmd=20` | one in three kept | 10940 | none |
| thin | `LIMITS dis= chg=` | one in three kept | 540 | none |
| thin | `pdu link from BMU cmd=12` | one in three kept | 266 | soc-accuracy |
| thin | `STATUS soc= min= max= t= flags=` | one in three kept | 279 | none |
| thin | `chain request cmd=05` | one in three kept | 196 | balancing |
| thin | `BALANCE state= masks= # # #` | one in three kept | 165 | none |
| thin | `pdu link from BMU cmd=13` | one in three kept | 7 | none |
| thin | `chain request cmd=01` | one in three kept | 3 | none |
| thin | `pdu link from BMU cmd=10` | one in three kept | 4 | none |
| thin | `CONT state= bus=` | one in three kept | 4 | none |
| gap | `chain request cmd=02` | 2 of 10 windows: 0.0..4.1, 36.9..41.0 | 504 | measure-rate, snapshot-sync |
| gap | `pdu link from BMU cmd=11` | 2 of 10 windows: 0.0..4.1, 36.9..41.0 | 154 | limits-rate |
| gap | `pdu link from BMU cmd=12` | every one of 10 windows | 400 | soc-accuracy |
| gap | `chain request cmd=05` | 8 of 9 windows: 0.0..4.1, 8.2..12.3, 16.4..20.5, 20.5..24.6, 24.6..28.7, 28.7..32.8, 32.8..36.9, 36.9..41.0 | 252 | balancing |
| gap | `chain request cmd=06` | 3 of 4 windows: 0.0..4.1, 8.2..12.3, 16.4..20.5 | 48 | none |
| freeze | `LIMITS dis= chg=` | chg | 544 | none |
| freeze | `LIMITS dis= chg=` | dis | 36 | none |
| freeze | `STATUS soc= min= max= t= flags=` | flags | 399 | none |
| freeze | `STATUS soc= min= max= t= flags=` | max | 398 | none |
| freeze | `STATUS soc= min= max= t= flags=` | min | 380 | none |
| freeze | `STATUS soc= min= max= t= flags=` | soc | 379 | none |
| freeze | `BALANCE state= masks= # # #` | state | 80 | none |
| freeze | `CONT state= bus=` | bus | 3 | none |
| freeze | `CONT state= bus=` | state | 4 | none |

## The run stops early

| Kept | Checks that still pass |
|---|---|
| 0% (0.0 s) | none |
| 25% (10.3 s) | chain-crc, auto-address, measure-rate, snapshot-sync, limits-rate, precharge, contactor-under-load, chain-utilization |
| 50% (20.5 s) | chain-crc, auto-address, measure-rate, snapshot-sync, limits-rate, precharge, bad-record, contactor-under-load, chain-utilization, charge-taper, undervoltage, soc-accuracy, balancing |
| 75% (30.8 s) | chain-crc, auto-address, measure-rate, snapshot-sync, limits-rate, precharge, comms-loss, bad-record, contactor-under-load, chain-utilization, charge-taper, undervoltage, soc-accuracy, balancing |
| 90% (36.9 s) | chain-crc, auto-address, measure-rate, snapshot-sync, limits-rate, precharge, comms-loss, bad-record, contactor-under-load, chain-utilization, charge-taper, undervoltage, thermal, soc-accuracy, balancing |
| 97% (39.8 s) | chain-crc, auto-address, measure-rate, snapshot-sync, limits-rate, precharge, comms-loss, bad-record, contactor-under-load, chain-utilization, charge-taper, undervoltage, thermal, soc-accuracy, balancing |

## The participant's console is empty

- `n0.log`: no verdict moves

## Which check rests on which event

A check rests on an event when removing the event moves its verdict.

| Event | Lines | Participant | Checks that move |
|---|---|---|---|
| `chain request cmd=20` | 16412 | yes | none |
| `APPLY tick= c= dis= chg= i=` | 4104 |  | none |
| `PHYS tick= c= dis= chg=` | 4104 |  | none |
| `chain request cmd=03` | 2799 | yes | auto-address, bad-record, comms-loss, measure-rate, snapshot-sync |
| `chain request cmd=02` | 2768 | yes | measure-rate, snapshot-sync |
| `chain reply cmd=83` | 2748 |  | bad-record, comms-loss |
| `SNAP seq= tick= mv= # # # dc= #` | 1583 |  | none |
| `TRUTH tick= mv= # # # dc= #` | 1230 |  | none |
| `pdu link from BMU cmd=11` | 810 | yes | bad-record, charge-taper, comms-loss, limits-rate, thermal |
| `LIMITS dis= chg=` | 810 | yes | none |
| `pdu link to BMU cmd=91` | 810 |  | none |
| `TRUTH tick= mv= # # # dc= # da= v10=` | 410 |  | contactor-under-load |
| `pdu link from BMU cmd=12` | 400 | yes | soc-accuracy |
| `STATUS soc= min= max= t= flags=` | 400 | yes | none |
| `pdu link to BMU cmd=92` | 400 |  | none |
| `chain request cmd=05` | 294 | yes | balancing |
| `BALANCE state= masks= # # #` | 248 | yes | none |
| `chain reply cmd=85` | 210 |  | none |
| `chain request cmd=06` | 132 | yes | comms-loss |
| `chain reply cmd=86` | 87 |  | none |
| `BLEED tick= mask= until=` | 54 |  | none |
| `DBG st= fail= bus= pv=` | 42 |  | none |
| `pdu link from BMU cmd=13` | 11 | yes | none |
| `pdu link to BMU cmd=93` | 11 |  | none |
| `chain request cmd=01` | 7 | yes | auto-address |
| `chain reply cmd=81` | 7 |  | auto-address |
| `pdu link from BMU cmd=10` | 6 | yes | none |
| `CONT state= bus=` | 6 | yes | none |
| `pdu link to BMU cmd=90` | 6 |  | precharge |
| `*** Booting Zephyr OS build v4.#.# ***` | 5 |  | none |
| `ADDRESSED` | 4 |  | none |
| `FAULT # t=` | 3 |  | none |
| `FAULT # start t=` | 2 |  | none |
| `FAULT # end t=` | 2 |  | none |
| `C READY n1` | 1 |  | none |
| `C READY n2` | 1 |  | none |
| `C READY n3` | 1 |  | none |
| `C READY n4` | 1 |  | none |
| `C READY` | 2 |  | none |
| `OPEN t=` | 1 |  | none |
