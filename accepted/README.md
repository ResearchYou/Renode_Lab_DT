# Accepted designs

Right firmware that differs from the reference where the statement leaves room. Each patch applies to
`reference/firmware`; `trusted/tools/run_mutations.sh prepare` puts them into the pack and `EXPECTED` has them as `pass`.
Each is the slowest design we could think of for its limit, so the limit is not copied from the reference.

| Patch | What it does | Limit | Its value | Nearest rejected |
|---|---|---|---|---|
| `f5_next_slot` | a frame with a wrong CRC is not asked for again in its slot; the next slot's `READ_ALL` is the re-read | F5 re-read 135 ms | 101 ms | a third round, 200 ms |
| `limits_one_slot_late` | sends in each slot the `LIMITS` the round before decided | records at most 200 ms old; 0/0 within 500 ms | 100 ms later than the reference | `near_limits_160ms`, for the period |
| `status_every_400ms` | `STATUS` in every fourth slot | `STATUS` every 500 ms | 400 ms | `near_status_600ms` |
