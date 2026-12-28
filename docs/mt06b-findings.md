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
## Q2 (F1, `limit_off_until_look`)

**Same event as F2:** yes. `limit_off_until_look@s1` has its worst window at 3680000–3689000 us
(42.74 %, mean -2404.7 rpm against cmd -4200 at `2730000 C cmd -4200 0`; seed 2 43.5 %), one
segment earlier inside the same command segment as F2's 3750000–3759000 (42.65 %; seed 2 43.46 %).
Both C variants delete the only calls that update `limit_ceil`/`floor_duty` (`sc_limit_step` in
`look()`), leave `limit_ceil = START_DUTY` (80) from `command()` (alternative steadycut.c:135) and
keep `speed_law()`'s `(out > limit_ceil && err > 0)` (alternative steadycut.c:86). The integrator
is therefore held and the duty is P-only, `err*24/100`, parking the motor at ~2405 rpm (duty
~438 permille) instead of 4200 rpm. In the alternative `chopped` is never set at steady state
(2.3 A < 3500 mA), so it is not what holds the integrator. Model `limit_off_until_look`
(`{"limit": "chop", "look_us": 200, "iset": 3500}`), seed 1: speed-band 0.30 % at `phase_us=0`
and 0.49 % at `phase_us=400` (same segment 0.11 % / 0.14 %; seed 2 0.36 % / 0.14 %).

**Does the C do what the model's option does?** The chopping test itself matches (all three
phases, |i| > 3500 mA, every 200 us), but no, the two differ in what they hand to `speed_law` and
in bridge re-enabling:

- `reference/alternatives-l2/limit_off_until_look/steadycut.c:85-87` keeps the stale
  `(out > limit_ceil && err > 0) || (out < floor_duty && err < 0)` terms in `held`, with
  `limit_ceil` fixed at 80 (`:135`) and `floor_duty` at 0 (`:136`), because its `look()` (`:93-115`)
  never writes them. The model with `limit == "chop"` does **not** call `held_by_limit`
  (motor.py:410 `if self.limit in ("bound", "comp")`), so its `held` (motor.py:406-412) has only
  the output-clamp terms `out >= 1000 && err > 0`, `out <= 0 && err < 0`, and `chopped && err > 0`.
  That single stale C term is the 42.74 % failure.
- C `look()` `:101-102` tests `ma[k] > 3500 || ma[k] < -3500` for k=0..2; model motor.py:523 tests
  `any(x > iset or (x < -iset and not one_sign) ...)` with `iset=3500` (identical when `one_sign`
  is false, as here), on `int(i*1000)` mA from `read()` (motor.py:606-607).
- C `:104-110` sets `duty = want`, on over sets `chopped = 1`, calls `sc_bridge_off()` in an
  irq-locked section and returns without driving; model motor.py:522-527 sets `self.cut = over`,
  `self.chopped |= over`, `self.duty = self.want`, then `self.apply()`, which turns the bridge off
  while `self.cut` is true (motor.py:330) and back on when `cut` is false.
- Bridge re-enable while chopped: C's `on_hall()` still calls `drive(code)` unconditionally (same
  as reference, alternative `:73`), so a Hall edge between two looks re-enables the bridge even
  when the last look chopped; model `on_hall` calls `apply()` (motor.py:372), which checks
  `self.cut`, and `cut` is only cleared at the next look (`self.cut = over`, motor.py:524), so it
  stays off until then.
- C `tick()` `:148-160` only does command/stall/speed_law; driving happens in the 200 us `look`
  timer (`:176`) and on Hall edges. Model `tick()` drives every tick when `limit != "bound"`
  (motor.py:504-505 `self.apply()`), so a new `want` reaches the bridge at the 1 ms tick as well.
- Look phase: C starts a free-running 200 us `k_timer` (`:176`); model puts `next_look` at
  `BOOT_US + phase % 200` where `phase` is the tick phase (motor.py:615), i.e. tied to the 1 ms
  tick, plus `look_us=200` (`motor.py:319`).
- C clears `chopped = 0` at the end of `speed_law()` (`:90`); model clears `self.chopped = False`
  at motor.py:420, same place. C has no `cut`; its bridge-off lasts only until the next
  on_hall/look.
