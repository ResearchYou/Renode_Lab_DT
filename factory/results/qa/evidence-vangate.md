# Evidence audit: vangate

Validator `67d749e` over the logs of `vg04-refdraw21`: 10 checks judged, 10 pass before any change.

| Change | Applied | Noticed | Not noticed |
|---|---|---|---|
| silence (events the participant causes) | 3 | 3 | 0 |
| gap (events the participant causes) | 23 | 21 | 2 |
| thin (events the participant causes) | 3 | 3 | 0 |
| freeze (events the participant causes) | 3 | 2 | 1 |

## Not noticed by any check

| Change | Event | Where | Lines | Checks that read it and allow it |
|---|---|---|---|---|
| gap | `can 0x300` | 2 of 10 windows: 0.0..3.0, 27.0..30.0 | 238 | cluster-period, no-flood, signal-packing |
| freeze | `can 0x300` | data | 4 | none |

## The run stops early

| Kept | Checks that still pass |
|---|---|
| 0% (0.0 s) | none |
| 25% (7.5 s) | cluster-period, signal-packing |
| 50% (15.0 s) | cluster-period, signal-packing, door-routing, timeout, firewall |
| 75% (22.5 s) | cluster-period, signal-packing, door-routing, timeout, firewall, uds-read |
| 90% (27.0 s) | cluster-period, signal-packing, door-routing, e2e-drop, timeout, firewall, uds-session, uds-read, uds-timing, no-flood |
| 97% (29.1 s) | cluster-period, signal-packing, door-routing, e2e-drop, timeout, firewall, uds-session, uds-read, uds-timing, no-flood |

## The participant's console is empty

- `n2.log`: no verdict moves

## Which check rests on which event

A check rests on an event when removing the event moves its verdict.

| Event | Lines | Participant | Checks that move |
|---|---|---|---|
| `can 0x101` | 9878 |  | signal-packing, timeout, uds-read |
| `can 0x130` | 6980 |  | signal-packing |
| `can 0x110` | 5962 |  | none |
| `can 0x300` | 1198 | yes | cluster-period, e2e-drop, firewall, no-flood, signal-packing, timeout |
| `can 0x210` | 614 | yes | door-routing, no-flood |
| `can 0x310` | 598 |  | door-routing |
| `can 0x1a0` | 596 |  | signal-packing |
| `can 0x7e8` | 50 | yes | uds-read, uds-session, uds-timing |
| `TRUTH t= speed_x100= gear= rtd=` | 29 |  | none |
| `UDS t= rx=` | 25 |  | uds-read, uds-session, uds-timing |
| `FAULT t= id= phase=` | 21 |  | none |
| `can 0x7e0` | 18 |  | uds-read, uds-session, uds-timing |
| `UDS t= tx=` | 18 |  | uds-read, uds-session, uds-timing |
| `UDS_STEP t= step= result=` | 10 |  | none |
| `TRUTH t= doors=` | 9 |  | none |
| `BOOT t= role= seed= level= can_rc=` | 4 |  | none |
| `UDS_STEP t= step= result= cf_gaps_us=` | 2 |  | none |
