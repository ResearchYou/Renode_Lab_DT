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
  as reference, alternative `:69`), so a Hall edge between two looks re-enables the bridge even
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

## Q3 (F3, `stall_underflow`)

The later read is the Hall ISR's `t_us` (`sc_time_us()` in `firmware/src/sc_io.c:78`, stored as
`last_edge`), not the tick's `now` (`sc_time_us()` at `steadycut.c:167`): the tick read its clock,
the Hall interrupt ran in between and stamped `last_edge` about 1 us later, and then
`sc_stalled(now, last_edge, 60000)` computed `d = now - last_edge = 0xFFFFFFFF`. The patched
`sc_stalled` (trusted/mutations/l2/stall_underflow.patch, removing `d < 0x80000000u`) returns
`0xFFFFFFFF > 60000`, so the tick trips at once.

- Seed 1: Hall edge `963280 H 3`; the callback's bridge writes are `963284 B 3 0 0 0`, `963285 B 3
  0 0 7430`, `963285 B 6 0 0 7430`; the tick's trip clears the bridge 1–2 us later at
  `963286 B 0 0 0 7430` (last_edge 963285 vs tick `now` 963284). The motor had been running since
  `279000 C cmd -4600 0`.
- Seed 2: `967280 H 4`, `967285 B 6 0 0 7689`, bridge off at `967287 B 0 0 0 7689` (last_edge
  967286 vs tick `now` 967285).
- Both seeds trip again the same way later (seed 1 off at 3083767, 5817387, 9022102, 10912587;
  seed 2 at 2715687, 3711926, 6738607, 9182522), because the next command restarts a stopped
  motor (`!running`).

What follows in the log: with the bridge off and no command the speed coasts to 0, so `speed-band`
is 100 % (`1219000–1228000` at target -4600, S lines `0.000`). At the jam `4829000 C jam 0 0` the
motor is off and stopped (`4828000 S ... 0.000 ...`), so `stall-trip` fails its `turning`
precondition at 0 us (bridge already off, `off=0` ≤ 150000). At both stops the bridge was already off
in the 100 ms before the stop (`6692000 C cmd 0 0` seed 1, `6881000` seed 2): seed 2's second stop
at 11031000 has 589 us (bridge was restarted at 9985000 `cmd -3200`), which is ≤ 20000, but the
first stop makes `had` false, so `stop` fails as in seed 1. Model (`stall_underflow` row has empty
options, i.e. reference) passes all checks: speed-band 0.69 % / 0.43 %, stall-trip 60821 / 59500
us, stop 454.9 / 137.5 us, hall-trip 5 us, restart 170.1 / 855.3 us.

**SPEC's sentence vs the patch:** the SPEC sentence is wrong: the edge between the two reads is
not only a host matter — it happens in a Renode run at 0.963 s (seed 1) and 0.967 s (seed 2), so the
row is not host-only. And the patch is more than the model's row: `WRONG["stall_underflow"]` is
`((2,), {})` (reference options, motor.py:996), while the C patch really removes the
`d < 0x80000000u` guard in `sc_pure.c`; the model cannot reproduce the race and keeps passing.
The host case `sc_stalled(100000, 100005, 60000)` catches the patch, but the run does too.

## Q4 (F4, `commutation_polled_1ms`)

- **hall-trip passes on the twin:** twin value **2 us** at both seeds (limit 5000 us) — seed 1
  `9024740 H 7` then `9024742 B 0 0 7660 0`, seed 2 `9180600 H 7` then bridge off 2 us later at
  9180602 — because the patch only removes `drive(code)` from `on_hall()`, while the reference
  invalid-code branch (`if (code == 0 || code == 7) trip()`) is still there and runs in interrupt
  context. Model value is **867000 us** (seed 1) / **805000 us** (seed 2), failing: in
  `motor.simulate` the `poll_comm` path skips `fw.on_hall()` altogether (motor.py:742 `if not
  o.get("poll_comm")`), and `tick()`'s `poll_comm` branch (motor.py:467-473) only updates
  code/period/edges without the code-0/7 trip check, so the fault never trips and the bridge stays
  on until the next command (`9887000` / `9985000`).
- **restart passes on the twin:** twin value **364 us** (seed 1) / **559 us** (seed 2) (limit
  50000 us) with the bridge off before both restart commands, because the invalid-code trip above
  turned the bridge off at 9024742 / 9180602. Model value is **170.08 us** / **855.35 us** — within
  the 50 ms limit, but `restart` also requires `not on_at(tr - 1000)` and fails `fine`: the fault
  restart command has the bridge still on 1 ms before it (9886000 / 9984000), since the hall fault
  did not trip.

## Q5 (message of `stop`, F3)

In `evaluate` (motor.py:922-928) `stop` fails if any of `stops >= 1`, `had`, or `worst <= STOP_US`
is false, where `had = had and off_span(t - 100_000, t) > 0` for every stop command (`a == 0`),
i.e. the bridge must have been on during the 100 ms before the stop. `grade.py:203` prints
`time from a stop to the bridge off is {worst} us (limit 20000 us)` and ignores `had`. In
`stall_underflow` the failing condition is **`had`** (bridge already off/tripped in the 100 ms
before the first stop: seed 1 bridge off since 5817387 before stop 6692000, worst 0 us; seed 2
bridge off since 6738607 before stop 6881000, worst 589 us at the second stop). Both `worst`
values are well under 20000 us, so the message reads as if 0 us failed a 20000 us limit. The
message should say that the bridge was already off for the 100 ms before a stop (no stop was
made from a running bridge), e.g. `the bridge was already off in the 100 ms before every stop
command (worst off time after a stop 0 us; limit 20000 us)`; the analogous precondition for
`stall-trip` is `turning` (failed at seed 1/2 with value 0 us because speed at jam-1000 is 0.000).
