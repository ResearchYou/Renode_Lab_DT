# Accepted designs

Right firmware that differs from the reference where the statement leaves room. Each patch applies to
`reference/firmware`; `trusted/tools/run_mutations.sh prepare` puts them into the pack and `EXPECTED` has them as `pass`.
Each presses one timing limit that the statement gives. "Reaches" is the worst of seeds 7, 9, 18, 31 and 33 in the host twin.

| Patch | What it does | Limit it presses | Reaches | Nearest rejected |
|---|---|---|---|---|
| `f5_next_slot` | does not ask again for a damaged frame; the next slot's `READ_ALL` is the re-read | `bad-record`: F5 re-read 135 ms | 101 ms | a re-read one round later, 200 ms |
| `read_all_after_11ms` | `READ_ALL` 11 ms after its `SNAPSHOT` instead of 2 | `comms-loss`: 0/0 within 500 ms (a dead slot gets longer); 20 ms of `snapshot-sync` | 494 ms; 11.5 ms | `near_comms_hold_6`; `near_snapshot_21ms` |
| `status_every_400ms` | `STATUS` in every fourth slot | `soc-accuracy`: a `STATUS` at least every 500 ms | 487 ms | `near_status_600ms` |
| `precharge_polled_every_50ms` | looks at the relay and the bus every 50 ms, not in every 10 ms tick | `precharge`: retry 180 to 220 ms after the opening | 217 ms | `near_f6_gap_230` |
| `opens_two_slots_later` | opens the mains after 320 ms within 50 A | `contactor-under-load`: opening within 500 ms | 394 ms | `arm_never_opens` |
| `limits_one_slot_late` | sends the last decision again at the start of a slot instead of the new one at its end | `bad-record`: F9 0/0 within 500 ms | 94 ms | - |

`limits_one_slot_late` is late only there: `main.c` sends the new limits in the same slot all the same, so it does not press the 200 ms
of `limits-table`, `charge-taper` and `thermal`.

## Two right designs that `bms14` refuses

- **`STATUS` every 500 ms**, the number the statement gives: a slot that slips makes a gap of 500 to 587 ms, and `soc-accuracy` allows 500.
- **Every `LIMITS` one slot behind the round it comes from**, inside the 200 ms of the statement (196.9 ms at worst for the taper step): after F4
  two frames still carry 0/0, 2 ms and 100 ms after the first good round. `limits-table` allows no time there and one late frame.

Both need another grader, so another image.
