# Evidence audit: aqualine

Validator `e217f1d` over the logs of `ref-p127`: 25 checks judged, 25 pass before any change.

| Change | Applied | Noticed | Not noticed |
|---|---|---|---|
| silence (events the participant causes) | 8 | 6 | 2 |
| gap (events the participant causes) | 76 | 11 | 65 |
| thin (events the participant causes) | 8 | 3 | 5 |
| freeze (events the participant causes) | 13 | 2 | 11 |

## Not noticed by any check

| Change | Event | Where | Lines | Checks that read it and allow it |
|---|---|---|---|---|
| silence | `HMI t= reg= v=` | whole run | 294 | none |
| silence | `bus write u01 r0000` | whole run | 187 | crc-valid, poll-coverage, register-map, noise-resync, bus-utilization |
| thin | `bus write u02 r0000` | one in three kept | 854 | crc-valid, poll-coverage, register-map, busy-retry, noise-resync, bus-utilization, dose-clamp |
| thin | `bus write u05 r0000` | one in three kept | 272 | crc-valid, poll-coverage, register-map, noise-resync, bus-utilization |
| thin | `bus read u01 r0000` | one in three kept | 224 | crc-valid, poll-coverage, register-map, noise-resync, bus-utilization |
| thin | `HMI t= reg= v=` | one in three kept | 196 | none |
| thin | `bus write u01 r0000` | one in three kept | 121 | crc-valid, poll-coverage, register-map, noise-resync, bus-utilization |
| gap | `bus write u02 r0000` | every one of 10 windows | 1282 | bus-utilization, busy-retry, crc-valid, dose-clamp, noise-resync, poll-coverage, register-map |
| gap | `APPLY t= tick= unit= fc= addr= n= v=` | 1 of 10 windows: 0.0..3.0 | 155 | alarm-word, busy-retry, hmi-heartbeat, scada-mirror |
| gap | `bus read u03 r0000` | every one of 10 windows | 866 | bus-utilization, crc-valid, noise-resync, poll-coverage, poll-period, register-map |
| gap | `bus read u04 r0000` | 9 of 10 windows: 0.0..3.0, 3.0..6.0, 6.0..9.0, 12.0..15.0, 15.0..18.0, 18.0..21.0, 21.0..24.0, 24.0..27.0, 27.0..30.0 | 789 | bus-utilization, crc-valid, noise-resync, poll-coverage, poll-period, register-map |
| gap | `bus write u05 r0000` | every one of 10 windows | 408 | bus-utilization, crc-valid, noise-resync, poll-coverage, register-map |
| gap | `bus read u01 r0000` | 9 of 10 windows: 0.0..3.0, 6.0..9.0, 9.0..12.0, 12.0..15.0, 15.0..18.0, 18.0..21.0, 21.0..24.0, 24.0..27.0, 27.0..30.0 | 295 | bus-utilization, crc-valid, noise-resync, poll-coverage, register-map |
| freeze | `bus write u02 r0000` | gap | 230 | none |
| freeze | `bus write u02 r0000` | hex | 99 | none |
| freeze | `APPLY t= tick= unit= fc= addr= n= v=` | fc | 315 | none |
| freeze | `APPLY t= tick= unit= fc= addr= n= v=` | n | 210 | none |
| freeze | `bus read u03 r0000` | gap | 145 | none |
| freeze | `bus read u04 r0000` | gap | 131 | none |
| freeze | `bus write u05 r0000` | gap | 41 | none |
| freeze | `bus read u01 r0000` | gap | 56 | none |
| freeze | `HMI t= reg= v=` | reg | 252 | none |
| freeze | `HMI t= reg= v=` | v | 280 | none |
| freeze | `bus write u01 r0000` | gap | 33 | none |

## The run stops early

| Kept | Checks that still pass |
|---|---|
| 0% (0.0 s) | none |
| 25% (7.5 s) | crc-valid, poll-coverage, register-map, hmi-heartbeat, frame-gap, poll-period, corrupt-frame-rejected, bus-utilization, scada-mirror, level-band, alarm-word, pump-cycling, dose-clamp, dose-antiwindup |
| 50% (15.0 s) | crc-valid, poll-coverage, register-map, hmi-heartbeat, frame-gap, poll-period, response-timeout, corrupt-frame-rejected, offline-detected, busy-retry, bus-utilization, scada-mirror, level-band, failsafe-dose, alarm-word, pump-cycling, dose-clamp, dose-antiwindup, pump-overtemp |
| 75% (22.5 s) | crc-valid, poll-coverage, register-map, hmi-heartbeat, frame-gap, poll-period, response-timeout, corrupt-frame-rejected, offline-detected, busy-retry, bus-utilization, scada-mirror, level-band, dose-response, failsafe-dose, alarm-word, pump-cycling, dose-clamp, dose-antiwindup, pump-overtemp, level-invalid-hold |
| 90% (27.0 s) | crc-valid, poll-coverage, register-map, hmi-heartbeat, frame-gap, poll-period, response-timeout, corrupt-frame-rejected, offline-detected, busy-retry, noise-resync, bus-utilization, scada-mirror, level-band, chlorine-band, dose-response, failsafe-dose, alarm-word, pump-cycling, dose-clamp, dose-antiwindup, pump-overtemp, level-invalid-hold |
| 97% (29.1 s) | crc-valid, poll-coverage, register-map, hmi-heartbeat, frame-gap, poll-period, response-timeout, corrupt-frame-rejected, offline-detected, busy-retry, noise-resync, bus-utilization, scada-mirror, level-band, chlorine-band, dose-response, turbidity-interlock, failsafe-dose, alarm-word, pump-cycling, dose-clamp, dose-antiwindup, pump-overtemp, level-invalid-hold, interlock-invalid |

## The participant's console is empty

- `n0.log`: no verdict moves

## Which check rests on which event

A check rests on an event when removing the event moves its verdict.

| Event | Lines | Participant | Checks that move |
|---|---|---|---|
| `bus write u02 r0000` | 1282 | yes | busy-retry, dose-clamp, poll-coverage |
| `APPLY t= tick= unit= fc= addr= n= v=` | 985 | yes | alarm-word, busy-retry, failsafe-dose, hmi-heartbeat, interlock-invalid, offline-detected, scada-mirror, turbidity-interlock |
| `bus read u03 r0000` | 866 | yes | poll-coverage, poll-period |
| `bus read u04 r0000` | 829 | yes | poll-coverage, poll-period, response-timeout |
| `STATE` | 745 |  | alarm-word, chlorine-band, dose-antiwindup, dose-response, failsafe-dose, level-band, level-invalid-hold, pump-cycling, pump-overtemp, scada-mirror, turbidity-interlock |
| `bus read-reply u03` | 719 |  | none |
| `bus read-reply u04` | 645 |  | failsafe-dose |
| `bus write u05 r0000` | 408 | yes | poll-coverage |
| `SENT t= len= hex=` | 356 |  | none |
| `bus read u01 r0000` | 337 | yes | corrupt-frame-rejected |
| `HMI t= reg= v=` | 294 | yes | none |
| `bus read-reply u01` | 280 |  | scada-mirror |
| `IDLE t= u= hex=` | 200 |  | none |
| `bus write u01 r0000` | 187 | yes | none |
| `reply write u02 r0000` | 116 |  | none |
| `FRAME t= len= st= gap= hex=` | 44 |  | busy-retry |
| `reply write u05 r0000` | 42 |  | none |
| `reply write u01 r0000` | 17 |  | none |
| `*** Booting Zephyr OS build v4.#.# ***` | 5 |  | none |
| `BOOT t= unit= faults= phase_ms=` | 5 |  | none |
| `FAULT t= id= n=` | 2 |  | none |
| `FAULT t= id= phase=` | 2 |  | none |
| `FAULT t= id= reg= v= len=` | 1 |  | corrupt-frame-rejected |
| `FAULT t= id= len=` | 1 |  | noise-resync |
| `SENT t= len= bcast= hex=` | 1 |  | none |
