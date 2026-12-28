# SteadyCut mt06b findings (level 2 matrix mismatches)

Worktree `~/lab-wt/steadycut-scn`, branch `steadycut/scenario` (base `e17d8d0c`). Level 2 flight on
image `mt06-l2`, rows under `~/lab-runs/mt06/m2/p1/output/batch/<row>@s{1,2}/output/` (p2 is
empty/duplicate pod; all quoted rows are from p1). No pod, no build, no image. Verified with
`~/lab-sessions/venv/bin/python -B` and scratch scripts under `~/lab-scratch/mt06b/`.

## Q1 (F2, `limit_ignored`)

Twin `limit_ignored@s1`: `speed-band = (False, 42.65, 10.0, 232 windows)`. The worst window is the
10 ms mean **3750000–3759000 us** (mean speed **-2408.8 rpm** against the command **-4200**; the
next windows are 42.64 %). The commanding event is `2730000 C cmd -4200 0`; the segment runs to
`3885000 C load 12 0` (settling ends at 3430000). At the window the log has (lines 3749160–3759000):

```
3749160 H 1
3749165 B 5 0 0 4369        duty 436.9 permille on phase C
3750000 S -778.0182 -252.200 -1.741 0.000 1.741 0.0320 0 2.373 0   w=-252.2 rad/s = -2408 rpm, ia=-1.741 A, ib=0, ic=+1.741 A, ipk 2.373 A, over 0
3751925 B 3 0 4380 0        duty 438.0 permille on phase B
3755000 S -779.2795 -252.173 0.000 2.194 -2.194 0.0320 0 2.194 0
3759000 S -780.2886 -252.185 2.121 -2.121 0.000 0.0320 0 2.121 0
```

Early in the same segment, with no limiter, the current overshoots: `2733000 S ... 0.000 6.444
-6.444 ... ipk 6.444 over 1000`, `2736000 S ... 0.000 9.876 -9.876 ... ipk 9.876 over 1000` (duty
816 permille at `2730693 B 6 0 8160 0`), then the duty decays and the speed parks at ~2408 rpm
with ~2.2–2.4 A phase current (below the 2800 mA setpoint), `over 0`. Seed 2 is the same at
2833000–3993000 with 43.46 % (2374 rpm against 4200).

Model, same seed 1, variant `limit_ignored` (`{"limit": "none"}`): with `phase_us=0` speed-band is
**0.12 %** (overall worst; same segment 0.12 %, mean -4205.0 rpm at 3510 ms, duty ~695 permille,
current ~2.4 A, log at 3800000 `S ... -440.317 ...` = -4203.8 rpm); with `phase_us=400` speed-band is
**0.18 %** overall (same segment 0.12 %). Seed 2: 0.13 % / 0.12 %.

**Why:** in the C `limit_ignored` patch `look()` is cut to `duty = want; drive(...)`, so the only
code that ever updated `limit_ceil` (`sc_limit_step`) is gone and `limit_ceil` stays at
`START_DUTY = 80` while `speed_law()` still computes `held = ... || (out > limit_ceil && err > 0) ||
...`; therefore the integrator is held on every tick once `err > 0` and `out > 80`, leaving a
P-only law `duty = err * 24 / 100`, whose balance with the load is 438 permille at -2408.8 rpm
(42.65 % error). The model's `{"limit": "none"}` only adds the `limit_ceil` hold for limits `bound`
and `comp` (`held_by_limit`, motor.py 410–412 and 422–426 return False for `none`), so the
integrator keeps integrating until the duty clamps and the steady-state error is 0.12–0.18 %.