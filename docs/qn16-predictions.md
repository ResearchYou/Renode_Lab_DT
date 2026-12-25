# qn16 predictions, written before the flights of each item. Never edited afterwards; measured numbers are added beside.

## Q7, first step (written 26 December 00:50, before any flight)
Change: quake_gen.p_scale() remembers its value per split of shares (it was computed again for every sample).
No draw, sample or truth file changes: no tree's share, no margin and no EXPECTED line moves. A draw of level 2
gets at least twice as fast (profile of 4 seeds: half the time is p_scale).

Measured (profile of seeds 1 to 4, level 2, this host): 270 s before, 123 s after; the same candidate counts
(697, 165, 6311, 537).
