# Accepted designs

Right firmware that differs from the reference where the statement leaves room. Each patch applies to
`reference/firmware`; `trusted/tools/run_mutations.sh prepare` puts them into the pack and `EXPECTED` has them as `pass`.
Each presses one timing limit that the statement gives. "Reaches" is the worst of seeds 7, 9, 18, 31 and 33 in the host twin.

| Patch | What it does | Limit it presses | Reaches | Nearest rejected |
|---|---|---|---|---|
| `f5_next_slot` | does not ask again for a damaged frame; the next slot's `READ_ALL` is the re-read | `bad-record`: F5 re-read 135 ms | 101 ms | a re-read one round later, 200 ms |
| `read_all_after_11ms` | `READ_ALL` 11 ms after its `SNAPSHOT` instead of 2 | `comms-loss`: 0/0 within 700 ms (a dead slot gets longer); 20 ms of `snapshot-sync` | 494 ms; 11.5 ms | `near_comms_hold_6`; `near_snapshot_21ms` |
| `status_every_500ms` | `STATUS` in every fifth slot | `soc-accuracy`: 500 ms, a gap of at most 650 ms | 587 ms | `near_status_700ms` |
| `precharge_polled_every_50ms` | looks at the relay and the bus every 50 ms, not in every 10 ms tick | `precharge`: retry 180 to 220 ms after the opening | 217 ms | `near_f6_gap_230` |
| `opens_two_slots_later` | opens the mains after 320 ms within 50 A | `contactor-under-load`: opening within 500 ms | 394 ms | `arm_never_opens` |
| `limits_from_last_slot` | every `LIMITS` is one slot behind the round it comes from | `charge-taper`, `thermal`, `limits-table`: 200 ms | 197 ms for the taper step at 4.15 V, 181 ms for the derating | records two rounds old, 300 ms |
