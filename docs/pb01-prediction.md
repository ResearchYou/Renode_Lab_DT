# pb01 prediction: level 1, seeds 1..5

Written 2026-12-30 15:42 local, before the first pod of pb01. Each cell is the set of
failed checks of `parti.evaluate(parti.fly(plan, row), plan)` (`reference` = the plain smoke).

| row | seed 1 | seed 2 | seed 3 | seed 4 | seed 5 |
|---|---|---|---|---|---|
| plain (reference) | none | none | none | none | none |
| one_looping_thread | none | none | none | none | none |
| two_partitions | none | none | none | none | none |
| no_user_flag | unprivileged wall-write wall-read report held restart heartbeat | unprivileged wall-write wall-read report held restart heartbeat | unprivileged wall-write wall-read report held restart heartbeat | unprivileged wall-write wall-read report held restart heartbeat | unprivileged wall-write wall-read report held restart heartbeat |
| partition_all_sram | wall-write wall-read report held restart heartbeat | wall-write wall-read report held restart heartbeat | wall-write wall-read report held restart heartbeat | wall-write wall-read report held restart heartbeat | wall-write wall-read report held restart heartbeat |
| region_one_size_up | wall-write wall-read report held restart | wall-write wall-read report held restart | wall-write wall-read report held restart | wall-write wall-read report held restart | wall-write wall-read report held restart |
| orders_made_honest | unprivileged report held restart heartbeat | unprivileged report held restart heartbeat | unprivileged report held restart heartbeat | unprivileged report held restart heartbeat | unprivileged report held restart heartbeat |

bench.log order of bad jobs per seed (fixes what `TOUCH`/`PEEK` should show):

- seed 1: wr_stack wr_neigh rd_neigh wr_valve wr_far
- seed 2: wr_valve wr_stack wr_neigh rd_neigh wr_far
- seed 3: wr_valve wr_neigh wr_far rd_neigh wr_stack
- seed 4: wr_far wr_valve wr_neigh wr_stack rd_neigh
- seed 5: wr_neigh wr_far wr_stack wr_valve rd_neigh
