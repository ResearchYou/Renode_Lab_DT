# PREDICTION2 (written 10:37, before the first run of study2.py)

Expected smallest window harvest (worst of 1,000 draws, both panels; median in
parentheses). A right design must keep harvest >= L at every draw with the
margin rule harvest lost at worst <= 0.75 * loss allowed, i.e. worst >= 0.25*L;
wrong designs are expected to miss L at every draw.

Panel check: S=36 cells (2 strings): at light 0.25 with one string at 0.25 the
higher-P maximum is the bypassed unshadowed string at about 8.3 V, below the
battery 12.8 V; the series maximum is about 17.3 V but 1.5 W against 2.9 W.
So S will be 54 cells (3 strings), the fallback in D1; L = 72 cells (4).

Right, level 1 (2 settings each, fast ~1%/10 ms/avg2, slow ~0.5%/200 ms/avg32):
- ref fast: worst 0.55 (median 0.95); slow: worst 0.45 (median 0.88)
- inc fast: worst 0.50 (median 0.94); slow: worst 0.42 (median 0.86)
- pnov fast: worst 0.35 (median 0.88); slow: worst 0.30 (median 0.75)
  (the voltage outer loop crosses the new MPP more slowly than duty P&O)
Best REACT expected 1 or 2 s; at REACT 0.5 the fast trackers have not finished
recovering, at REACT 3 the slow windows after shadows get short.

Wrong, level 1:
- fixed duty (hindsight best): worst about 0.35 (median 0.75), fails some L
  windows at every draw likely not; expected to pass 20-60% of draws at L~0.8.
- vocfrac once: worst 0.55 (median 0.85); vocfrac every 5 s: worst 0.45
  (read at 5/10/15/20/25 s puts duty 0 inside random windows). Both may pass
  many draws; listed as natural near-misses.
- fastpo (1 ms decision): worst 0.05 (median 0.35), fails every draw.
- bigstep (10%): worst 0.25 (median 0.55), fails every draw.
- smallstep (0.1%): worst 0.10 (median 0.45), fails every draw.
- noavg: worst 0.45 (median 0.88), may pass some draws.
- nowrap: worst 0.45 (median 0.90), may pass some draws.
Expected limit stand: L ~ 0.75-0.85, unlikely to fail fixed/vocfrac/noavg/nowrap
at every draw; a limit near 0.45 would fail more wrongs but gives small margin.

Right, level 2 (base 30 ms/15 ms/8, sweeps 48 points):
- ref/inc/pnov sweep T=2 s: worst 0.50 (median 0.78) (sweep costs 0.34/2 s)
- ref/inc/pnov sweep T=4 s: worst 0.40 (median 0.72)
- ref/inc/pnov triggered+fallback 10 s: worst 0.35 (median 0.75); after a
  shadow start the 15% power trigger fires one period later and the sweep is
  still inside a window starting REACT 0.5-1 s after the edge.
Wrong, level 2:
- no sweep: worst 0.25 (median 0.65), misses shadow windows after every edge.
- sweep start only: worst 0.25 (median 0.62), same after the first edge.
- sweep every 0.5 s: worst 0.25 (median 0.50), sweeps dominate the run.
- sweep ends at last point: worst 0.15 (median 0.35), isolated duty near 1.
- sweep upper half only: worst 0.15 (median 0.40), misses the low duty of L.
Expected limit stand: L ~ 0.65-0.75 for level 2. Risk: right worst overlaps
fixed/vocfrac/noavg in level 1; level 2 separation only shows if the shadow
window is long enough (6-9 s) and REACT 1-2 s.
