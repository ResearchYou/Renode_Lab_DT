# rl06: what the never-sleeping rows showed (`rl06-c`, `rl06-d`, level 1, seed 1)

SPEC section 5 leaves spinning firmware unflown. Flown with the grader's busy limit 0.6 and no processor budget:

| Row | Ending | Renode CPU s |
|---|---|---|
| `rl_scan` without its sleep | fail, busy limit at the 2 s mark | 32 |
| `rl_start` loops on `rl_now_us()` | fail, busy limit at the 2 s mark | 12 |
| loop around `k_yield()` | fail, busy limit at the 2 s mark | 91 |
| never sleeps from 31.7 s on | **pass, 24 of 24** | 246 |
| resets itself from 31.7 s on, after every boot | **void**, wall limit 900 s at 51.8 s | 880 |

Two things the busy limit does not see, for step 4:
- It is the share since the start, so a loop that begins late stays under it (largest slice share 1.0, last mark 0.21).
- A reset sets Renode's instruction counter back, so the slices of the reset loop read share 0.0 while each costs about
  85 CPU s. Only the processor budget (`completion`'s `turned_dear` rule) can blame that firmware.
