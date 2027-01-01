# HelioCharge mppt-probe 2 (helio2, candidate C7): windows, two panels, REACT

**Verdict: GO with limits** (review, 1 January). Judge the smallest harvest of the windows that open REACT after
each change of the sky; limit 0.95; REACT 3 s at level 1 and 2 s at level 2; changes at least 2.5 s apart. Every wrong
design fails on every draw, and right designs of three kinds pass over a wide area of settings.

| | Right, worst draw | Wrong, best draw |
|---|---|---|
| Level 1 (400 draws, REACT 3 s) | 0.989 (`pnov_fast`), 0.994 (`ref_fast`), 0.995 (`inc_fast`) | `vocfrac` 0.946, `vocfrac5` 0.880, `fixed` 0.845, `bigstep` 0.804, `fastpo` 0.056 |
| Level 2 (2 x 400 draws, REACT 2 s) | 0.993 (`ref_trig`), 0.994 (`inc_trig`), 0.973 (`pnov_trig`) | `no_sweep` and `sweep_start` 0.638, `sweep_0p5` 0.742, `sweep_endlast` 0.848 |

The worker's first reading was NO GO. Three things stood behind it, and the first was ours:

1. **The brief called a setting right that is too slow**: 0.5 % steps every 200 ms cross the curve in 10 s and more
   (0.881). With it as the worst right design the margin rule pushed the limit to 0.84, where fixed duty passes.
2. **A bug of the design model**: a sweep left its power sum behind, so the next sweep compared sums of two sweeps and
   every setting but the default one swept for ever (`trackers2.c`, the sum starts at zero now).
3. **A sky nobody can follow**: a shadow began 0.2 s after a ramp ended, in the middle of the sweep the ramp had caused. Shadows
   begin 2.5 to 3.0 s after a ramp now, last 4.5 to 6 s and end 1.0 to 1.6 s before the next one.

## What changed from the first probe

- D1 hand check: S = 36 cells (2 strings) at light 0.25 with one string at
  0.25 has its higher-P maximum at Vmp 7.88 V (2.744 W, bypassed unshadowed
  string), below the battery 12.8 V; series maximum 16.22 V is only 1.5 W.
  S is therefore **54 cells (3 strings)** as D1 allows; L = 72 cells (4).
  At g=0.25 f=1 S is 25.02 V, L 33.36 V, both above the battery.
- Panel voltage sensing 60 V, 12 bits; current 2 A and battery 20 V as before.
  Battery slow rise off (open 12.2-12.8 V), no battery masks in the harvest.
- D2 numbers as first flown (the review changed the shadows, point 3 above). 30 s runs, 3 or 4 cloud edges (ramps 0.3-1.5 s,
  start separation >= 5 s, factor >= 1.8), level 2 two shadows 6-9 s at light
  >= 0.85 (bands 0.85-1.0 and 0.25-0.45), non-overlapping edges; shadow margin
  is either 0.2 s (no small window) or 3.5-4.2 s (window survives REACT 3).
  Sky rejects for layout: see skystats; the 20 % power-maxima rule rejected
  0 of 800 shadow draws (`study2.py skystats --draws 100 --level 2`).
- D3 windows: REACT after the end of every edge and after the start, until
  the next edge starts (empty windows skipped). REACT 0.5, 1, 2, 3 s all
  evaluated in one plant run (4 window sets per run). Harvest = tracked energy
  / ideal energy in the window; run = smallest harvest.
- D4 right level 1: ref/inc fast (1 %, 10 ms, avg 2, settle 8) and slow
  (0.5 %, 200 ms, avg 32, settle 15); pnov fast (10 ms, avg 2, 1 V) and slow
  (200 ms, avg 32, 0.5 V). Wrong level 1: fixed duty 455 (best mean harvest
  over 20 draws of both panels, 0.8174), vocfrac 0.76 once and every 5 s,
  1 ms P&O, 10 % step, 0.1 % step, no average, no turn-around. Level 2 right:
  ref/inc/pnov periodic T=2, 4 s and triggered + 10 s fallback. Wrong level 2:
  no sweep, sweep at start, sweep every 0.5 s, sweep ends at last point,
  upper-half sweep (500..940).
- Sweep implementation: 48 points 0..940 step 20, 5 ms settle + 2 averages as
  the first probe (0.34 s), plus 33 ms extra settle on the duty-0 first point
  and an 80 ms hold after restoring the best duty. Before the change the
  input capacitor made duty 0 look like 35 W for 7 ms and the sweep picked
  duty 0 (harvest 0.0); after it a full sweep costs about 0.45 s. This is the
  only change to the first probe's sweep cost; D2 and REACT numbers unchanged.
- Q3: L1 at REACT 3 s, L=0.83, 100 draws: 114/120 settings pass worst
  (the 6 failures are all step 0.2 %, period 200 ms, any average); worst range
  0.771-0.999 (`Q3_L1.json`). L2 at REACT 1 s, L=0.26: 30/30 settings pass
  (everything), worst range 0.374-0.910 (`Q3_L2.json`); the low cap makes it
  everything. L1 grid: step 2/5/10/20 counts, period 5..200 ms, avg 1..32;
  L2 grid: T 0.5/1/2/4/8/20 s, points 8/12/24/48/96.

## Reproduce (from a clean checkout of dev/mppt-probe)

```bash
export TMPDIR=$HOME/lab-scratch/helio2/tmp PYTHONDONTWRITEBYTECODE=1
cd factory/spikes/mppt-probe
~/lab-sessions/venv/bin/python -B study2.py check          # 31 s
~/lab-sessions/venv/bin/python -B study2.py skystats --draws 100 --level 2
~/lab-sessions/venv/bin/python -B study2.py study --level 1 --draws 1000 \
    --bases 1,50001 --out ~/lab-runs/helio2/Q1.json         # 18m41s
~/lab-sessions/venv/bin/python -B study2.py study --level 2 --draws 1000 \
    --bases 1,50001 --out ~/lab-runs/helio2/Q2.json         # 16m56s
~/lab-sessions/venv/bin/python -B study2.py q3 --level 1 --react 3.0 --limit 0.83 \
    --draws 100 --out ~/lab-runs/helio2/Q3_L1.json
~/lab-sessions/venv/bin/python -B study2.py q3 --level 2 --react 1.0 --limit 0.26 \
    --draws 100 --out ~/lab-runs/helio2/Q3_L2.json
~/lab-sessions/venv/bin/python -B study2.py detail --level 1 --designs \
    fixed,vocfrac,bigstep --draws 20 --base 1 --react 3.0 \
    --out ~/lab-runs/helio2/Q4.json
```

## What a scenario can build on this

- **Level 1**: one panel maximum, light ramps. Limit 0.95 (0.955 keeps a little more distance to `vocfrac`, whose best draw is
  0.9466 on 2 x 1000 draws). Mistakes that count: a fixed duty, a fraction of the open voltage taken once or every 5 s,
  steps faster than the converter settles (1 ms), steps of 10 %. **No mistakes here**: no averaging, no turn at the end of
  the duty range, steps of 0.1 % (0.960 at the worst); they are not rows of a matrix.
- **The area of right settings**: 101 of 120 settings (steps of 0.2 to 2 %, one every 5 to 200 ms, averages of 1 to 32
  samples) pass all of 100 draws; the 19 others are the slow ones: 0.2 % every 50 ms without averaging, every 100 or 200 ms,
  and 0.5 % every 200 ms. The statement must give the slowest speed that is asked for.
- **Level 2**: a shadow gives the curve two maxima. Right: a sweep after the power changed by 15 %, at once or when it is steady
  again. Wrong: never, only at the start, twice a second, staying at the sweep's last point. A sweep every 2 or 4 s with no
  look at the power fails almost always (median 0.70 and 0.85, best 0.961): it is late for a change or costs too much.
  **Mixed**: `sweep_upper` (half of the range) passes some draws (best 0.989), so the plan must put the higher maximum
  below the middle at least once a run before it can be a row; `pnov_steady` falls to 0.41 in 5 % of the draws, not explained.
- **The sweep's settings** (32 on 200 draws): 21 pass at REACT 2 s, 29 at 3 s. What fails is the long sweep: 48 points of 2 % with
  10 ms each take 0.6 s and more, and a shadow or the next ramp falls into it; points of 4 or 8 % pass from 3 or 5 ms to 20 ms. Three
  settings with a median of 0.995 fail on single draws (1 % with 3 ms 0.797 and 2 % with 5 ms 0.943, both "when steady"; 8 % with 3 ms 0.473), and `ref_steady` itself has 0.941 as the worst of 800 draws:
  the specification has to say why before it promises a range. REACT 3 s would pass more settings, but lets wrong ones
  through (`sweep_endlast` 0.933, a sweep every 4 s 0.997).
- Panel S has 54 cells: with 36 the shadowed maximum lies under the battery's voltage and cannot be reached.
- Cost in the twin from the first probe: 206 to 235 processor seconds for 60 virtual seconds; two panels of 30 s are one such run.
- Not measured: none of this has flown. The twin's ADC and PWM path is the first probe's; the plant here is C on the host.

Tables: `~/lab-runs/helio2rev/` (`review2.py table LEVEL DRAWS BASE`, `review2.py grid DRAWS BASE`).
