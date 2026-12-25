# qn16 predictions, written before the flights of each item. Never edited afterwards; measured numbers are added beside.

## Q7, first step (written 26 December 00:50, before any flight)
Change: quake_gen.p_scale() remembers its value per split of shares (it was computed again for every sample).
No draw, sample or truth file changes: no tree's share, no margin and no EXPECTED line moves. A draw of level 2
gets at least twice as fast (profile of 4 seeds: half the time is p_scale).

Measured (profile of seeds 1 to 4, level 2, this host): 270 s before, 123 s after; the same candidate counts
(697, 165, 6311, 537).

## Q1: no constant Pd (written 26 December 00:56, before any flight of the new draw)
Draw, level 2: a run is taken only if the largest Pd of the working stations is more than 2.25 times the smallest
(2.25 = 1.5 ** 2: then no constant is within the factor 1.5 of both).
- The best constant passes 0 of 300 draws (by construction). On the draw before this change: about 1 % (qn15 said
  1.0 % of its 300).
- About 1 % of the seeds get another event (those a constant could pass); the others keep theirs.
- l2/reference: 50 of 50; no margin of margins.json moves by more than 1 % (the four Renode seeds keep their events
  unless a constant could pass them). l2/pd-from-peak: 0 of 50, as before.
- tests/mutations_l2/EXPECTED: no line changes (pd-constant already fails at every seed).
