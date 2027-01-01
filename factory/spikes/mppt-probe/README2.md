# HelioCharge mppt-probe 2 (helio2, candidate C7): windows, two panels, REACT

**Verdict: NO GO for a limit that fails every wrong design at every draw.**
Level 1 at REACT 3 s the right designs' worst harvest is 0.8788 (slow ref/inc,
L), so the 25 % margin rule caps the limit at L <= 0.838; two wrong designs fail
every draw there (1 ms P&O: best 0.113; 10 % step: best 0.8045), but fixed duty
(best 0.846), Voc-fraction once/5 s (best 0.947/0.889), 0.1 % step (0.997),
no-average (0.997) and no-turn-around (0.997) pass some or all draws. The
numbers say fixed, Voc-fraction, 0.1 % step, no-average and no-turn-around are
no mistakes at all for this judge (worst as good as the slow reference or
better). Level 2 is worse: the right designs' worst is 0.448 (`pnov_trig`, one
draw in 2000, the rest median 0.99), so L <= 0.264 keeps the margin; every
wrong sweep design has median >= 0.52 and passes many draws. Predictions:
PREDICTION2.md (10:37). Runs in `~/lab-runs/helio2/`.

## What changed from the first probe

- D1 hand check: S = 36 cells (2 strings) at light 0.25 with one string at
  0.25 has its higher-P maximum at Vmp 7.88 V (2.744 W, bypassed unshadowed
  string), below the battery 12.8 V; series maximum 16.22 V is only 1.5 W.
  S is therefore **54 cells (3 strings)** as D1 allows; L = 72 cells (4).
  At g=0.25 f=1 S is 25.02 V, L 33.36 V, both above the battery.
- Panel voltage sensing 60 V, 12 bits; current 2 A and battery 20 V as before.
  Battery slow rise off (open 12.2-12.8 V), no battery masks in the harvest.
- D2 numbers kept as written. 30 s runs, 3 or 4 cloud edges (ramps 0.3-1.5 s,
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

- Level 1 windows: use REACT 3 s and L ~0.83-0.84 only if the wrong set is
  1 ms P&O and 10 % step; do not call fixed duty, Voc-fraction, 0.1 % step,
  no-average or no-turn-around wrong at this limit. Fixed duty (best hindsight)
  and Voc-fraction are within a few % of the slow reference.
- Level 2: sweep cost (0.45 s) and shadow local maxima make triggered sweeps
  good in the median (0.99) but one draw hits 0.448; periodic T=2 s is the
  most uniform right design (worst 0.78 at REACT 1 s). Wrong sweep designs
  overlap right worst at every draw: needs a median/judged-draw limit or a
  longer shadow window.
- Panel S must be 54 cells for a 2-string bypassed shadow maximum to stay
  above the battery; two strings alone leave 7.88 V < 12.8 V at low light.
