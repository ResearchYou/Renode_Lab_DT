# Evidence audit: quakenet

Validator `09be3d5` over the logs of `rv-ref2`: 6 checks judged, 6 pass before any change.

| Change | Applied | Noticed | Not noticed |
|---|---|---|---|
| silence (events the participant causes) | 11 | 11 | 0 |
| gap (events the participant causes) | 60 | 48 | 12 |
| thin (events the participant causes) | 7 | 7 | 0 |
| freeze (events the participant causes) | 29 | 6 | 23 |

## Not noticed by any check

| Change | Event | Where | Lines | Checks that read it and allow it |
|---|---|---|---|---|
| gap | `rx HEARTBEAT S1` | 2 of 10 windows: 0.0..4.5, 40.3..44.8 | 4 | heartbeat-rate, sync-accuracy |
| gap | `rx HEARTBEAT S2` | 2 of 10 windows: 0.0..4.5, 40.3..44.8 | 4 | heartbeat-rate, sync-accuracy |
| gap | `rx HEARTBEAT S3` | 2 of 10 windows: 0.0..4.5, 40.3..44.8 | 4 | heartbeat-rate, sync-accuracy |
| gap | `rx HEARTBEAT S4` | 2 of 10 windows: 0.0..4.5, 40.3..44.8 | 4 | heartbeat-rate, sync-accuracy |
| gap | `rx HEARTBEAT S5` | 2 of 10 windows: 0.0..4.5, 40.3..44.8 | 4 | heartbeat-rate, sync-accuracy |
| gap | `rx HEARTBEAT S6` | 2 of 10 windows: 0.0..4.5, 40.3..44.8 | 4 | heartbeat-rate, sync-accuracy |
| freeze | `rx HEARTBEAT S1` | off_us | 21 | none |
| freeze | `rx HEARTBEAT S1` | rms_ug | 20 | none |
| freeze | `rx HEARTBEAT S1` | seq | 21 | none |
| freeze | `rx HEARTBEAT S1` | status | 2 | none |
| freeze | `rx HEARTBEAT S2` | off_us | 21 | none |
| freeze | `rx HEARTBEAT S2` | rms_ug | 21 | none |
| freeze | `rx HEARTBEAT S2` | seq | 21 | none |
| freeze | `rx HEARTBEAT S2` | status | 1 | none |
| freeze | `rx HEARTBEAT S3` | off_us | 20 | none |
| freeze | `rx HEARTBEAT S3` | rms_ug | 21 | none |
| freeze | `rx HEARTBEAT S3` | seq | 21 | none |
| freeze | `rx HEARTBEAT S3` | status | 2 | none |
| freeze | `rx HEARTBEAT S4` | off_us | 21 | none |
| freeze | `rx HEARTBEAT S4` | rms_ug | 21 | none |
| freeze | `rx HEARTBEAT S4` | seq | 21 | none |
| freeze | `rx HEARTBEAT S4` | status | 2 | none |
| freeze | `rx HEARTBEAT S5` | off_us | 21 | none |
| freeze | `rx HEARTBEAT S5` | seq | 21 | none |
| freeze | `rx HEARTBEAT S6` | off_us | 20 | none |
| freeze | `rx HEARTBEAT S6` | rms_ug | 21 | none |
| freeze | `rx HEARTBEAT S6` | seq | 21 | none |
| freeze | `rx HEARTBEAT S6` | status | 2 | none |
| freeze | `rx PICK S4` | off_us | 1 | none |

## The run stops early

| Kept | Checks that still pass |
|---|---|
| 0% (0.0 s) | no-false-pick |
| 25% (11.2 s) | heartbeat-rate, sync-accuracy, no-false-pick, sensor-health |
| 50% (22.4 s) | heartbeat-rate, sync-accuracy, no-false-pick, sensor-health |
| 75% (33.6 s) | heartbeat-rate, sync-accuracy, no-false-pick, sensor-health |
| 90% (40.3 s) | heartbeat-rate, sync-accuracy, pick-accuracy, no-false-pick, sensor-health, retransmit |
| 97% (43.5 s) | heartbeat-rate, sync-accuracy, pick-accuracy, no-false-pick, sensor-health, retransmit |

## The participant's console is empty

- the participant writes none of the evidence files

## Which check rests on which event

A check rests on an event when removing the event moves its verdict.

| Event | Lines | Participant | Checks that move |
|---|---|---|---|
| `tx BEACON S0` | 220 |  | retransmit |
| `rx HEARTBEAT S1` | 22 | yes | heartbeat-rate, sensor-health |
| `rx HEARTBEAT S2` | 22 | yes | heartbeat-rate, sensor-health |
| `rx HEARTBEAT S3` | 22 | yes | heartbeat-rate, sensor-health |
| `rx HEARTBEAT S4` | 22 | yes | heartbeat-rate, sensor-health |
| `rx HEARTBEAT S5` | 22 | yes | heartbeat-rate, sensor-health |
| `rx HEARTBEAT S6` | 22 | yes | heartbeat-rate, sensor-health |
| `t= fault # skip sf=` | 5 |  | none |
| `rx PICK S4` | 2 | yes | pick-accuracy, retransmit |
| `*** Booting Zephyr OS build v4.#.# ***` | 1 |  | none |
| `boot role= origin_ms= f5_origin_ms= flags=` | 1 |  | none |
| `rx PICK S6` | 1 | yes | pick-accuracy |
| `rx PICK S1` | 1 | yes | pick-accuracy |
| `rx PICK S2` | 1 | yes | pick-accuracy |
| `rx PICK S3` | 1 | yes | pick-accuracy |
| `t= fault # slot= reply= n= bytes=` | 1 |  | none |
