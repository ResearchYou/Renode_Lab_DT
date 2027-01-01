# rl04 predictions (written 12:48, before the first pod; never edited later)

Assumed, not measured. Seeds 1..3; the host column is what `yard.evaluate` fails on the host model's own log
(`yard.fly`, hub `yard.py` sha256 `20bb17b44cc1`), which is also what the
twin is predicted to fail: the twin flies the same rules with the C smoke firmware.

## Times and cost

| Quantity | Predicted |
|---|---|
| input edge to the scan that sees it (10 ms scan) | least 0, median 5 ms, most 10 ms |
| scan to output (pin or register write) | under 0.1 ms |
| processor seconds (renode user+sys), level 1 run (about 57 virtual s) | 20 s |
| processor seconds, level 2 run (about 71 virtual s) | 25 s |
| two flights of one seed | byte-identical `rail.log` |

## Rows (switch names are the host model's; `reference` is the smoke with no switch)

Level 1: `reference`, `look95_desk_first` (the accepted design), `silent` (the stubs), and the five mutants I think
most likely in a student's code: `green_before_detection`, `no_point_stop`, `no_route_lock`, `ignores_occupied`,
`no_point_timeout`.
Level 2: `reference`, `look95_desk_first`, `silent`, `no_debounce` (releases on the flicker),
`release_without_next` (frees a section before the next is occupied), `release_whole_l2`, `cancel_immediate`,
`green_on_point_loss`.

## Failed checks predicted, seeds 1 to 3 (same for all three seeds)

| Level | Row | Failed checks |
|---|---|---|
| 1 | reference, look95_desk_first | none |
| 1 | silent | answers points aspect lock release grant safety |
| 1 | green_before_detection | answers aspect release safety |
| 1 | no_point_stop | points |
| 1 | no_route_lock | answers lock safety |
| 1 | ignores_occupied | answers aspect lock grant safety run-completes |
| 1 | no_point_timeout | answers |
| 2 | reference, look95_desk_first | none |
| 2 | silent | answers points aspect lock release debounce cancel grant safety |
| 2 | no_debounce | answers points lock debounce grant safety |
| 2 | release_without_next | answers points lock debounce grant safety |
| 2 | release_whole_l2 | answers release cancel grant safety run-completes |
| 2 | cancel_immediate | answers lock release cancel safety run-completes |
| 2 | green_on_point_loss | aspect |
