# ss05 prediction (written before the first pod, not edited)

Written 31 Dec 2026, 13:05 local. References not yet written.

## Failed checks of the starters, seed 1

| Starter | Graded run | Flight without the host suite (`run_cluster.sh start*`) |
|---|---|---|
| level 1 (stubs) | fails `host-tests` (the stubs return zeros), no flight | `answers position reported no-loss enable soft-limit pause deadline`: nothing answers, the stage gives up after three requests; `run-completes` passes |
| level 2 (level 1 reference) | build and `host-tests` pass, flies, fails `answers position home` | the same three |

Why only three at level 2: `ss_home` is empty, so both homes time out and `stage.evaluate` skips
every move after a home that was never answered (`position` says so; `reported`, `deadline`,
`path`, `stop`, `slip` and `soft-limit` then judge nothing and pass). The level 1 code refuses the
x targets outside the limits and loses no step.

## Typed lines

Level 1 about 130 (pure functions 50, `slidestage.c` 80). Level 2 about 130 more.

## Smallest margin

Level 1: move time, about 27 % (short move of 25 steps after a reversal). Level 2: the same
quantity, about 27 %; the slow home approach next (about 30 %).
