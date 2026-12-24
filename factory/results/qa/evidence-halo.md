# Evidence audit: halo

Validator `337f882` over the logs of `hc13-ref-l2-p0-v3`: 10 checks judged, 10 pass before any change.

| Change | Applied | Noticed | Not noticed |
|---|---|---|---|
| silence (events the participant causes) | 5 | 5 | 0 |
| gap (events the participant causes) | 23 | 23 | 0 |
| thin (events the participant causes) | 5 | 5 | 0 |
| freeze (events the participant causes) | 18 | 9 | 9 |

## Not noticed by any check

| Change | Event | Where | Lines | Checks that read it and allow it |
|---|---|---|---|---|
| freeze | `hk` | cmds | 699 | none |
| freeze | `hk` | lat | 985 | hk-latency |
| freeze | `hk` | seq | 980 | none |
| freeze | `hk` | tc | 910 | none |
| freeze | `sci-out` | bytes | 252 | none |
| freeze | `sci-out` | lat | 257 | none |
| freeze | `sci-out` | nbits | 255 | none |
| freeze | `ack` | want | 26 | none |
| freeze | `log` | len | 2 | none |

## The run stops early

| Kept | Checks that still pass |
|---|---|
| 0% (0.0 s) | none |
| 25% (2.5 s) | boot, hk-deadline, hk-latency, hk-consistent, meteo-fresh, no-safe-mode |
| 50% (5.0 s) | boot, hk-deadline, hk-latency, hk-consistent, meteo-fresh, uplink, no-safe-mode |
| 75% (7.5 s) | boot, hk-deadline, hk-latency, hk-consistent, meteo-fresh, uplink, dump-log, no-safe-mode |
| 90% (9.0 s) | boot, hk-deadline, hk-latency, hk-consistent, meteo-fresh, science, uplink, dump-log, no-safe-mode, trace |
| 97% (9.7 s) | boot, hk-deadline, hk-latency, hk-consistent, meteo-fresh, science, uplink, dump-log, no-safe-mode, trace |

## The participant's console is empty

- the participant writes none of the evidence files

## Which check rests on which event

A check rests on an event when removing the event moves its verdict.

| Event | Lines | Participant | Checks that move |
|---|---|---|---|
| `sync` | 990 |  | dump-log |
| `hk` | 990 | yes | boot, dump-log, hk-consistent, hk-deadline, hk-latency, meteo-fresh, no-safe-mode |
| `sci-sent` | 258 |  | none |
| `sci-out` | 258 | yes | science |
| `cmd` | 135 |  | trace, uplink |
| `ack` | 135 | yes | uplink |
| `trace` | 7 | yes | trace |
| `log` | 6 | yes | dump-log |
| `req` | 3 |  | dump-log |
| `clock` | 2 |  | none |
| `*** Booting Zephyr OS build v4.#.# ***` | 1 |  | none |
| `plan` | 1 |  | science |
| `HALO_EV drops n=` | 1 |  | none |
