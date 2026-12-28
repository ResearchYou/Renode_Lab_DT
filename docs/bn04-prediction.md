# bn04: prediction, before any change (written 04:18, 28 Dec)

Model values are the hub's `bus.py` on seeds 1..20 and 50001..50020.

## Q1: worst twin value of each timed or counted quantity (model's worst in brackets)

| Quantity | Limit | Level 1 | Level 2 |
|---|---|---|---|
| first byte after a token or poll, us | 15000 | <= 30 (16) | <= 40 (16) |
| reply or Reply Postponed, us | 250000 | <= 40 (16) | <= 60 (16) |
| token sent again / search poll, us | 18000..42000 | - | 25000..26100 (25501..25993) |
| from the slot start, us | -4000..6000 | - | -500..0 (-496..-8) |
| tokens between polls | 16..70 | - | 50..50 |
| tokens to a new master | 300 | - | about 200 (195) |
| new master when alone, us | 7000000 | - | about 2.9 million (2872389) |
| report when alone, us | 600000 | - | under 60000 (42486) |
| tokens a report waited | 6 | 2 (2) | 4 (4) |
| tokens ready data waited | 4 | - | 2 (2) |

Both references pass every check on 40 of 40 seeds at each level. No margin under 25 %.

## Q2: level 1's reference on a level 2 plan, seeds 1..5

The same set on every seed, twin = model: `lost-token retry search new-master poll-rate postponed
deferred sole` fail; no level 1 check fails. The dead successor gets one token each time the node
holds it, and a model master's slot (after 500 ms of silence) restarts the ring.

## Q3, Q4: rows where the twin differs from the model

None for Q3 (every accepted and tolerated row passes on both). In Q4 the check sets are equal, with
`hangs_on_bad_data` (level 1) the one I would expect to differ by a check, since its set depends on
when the wrong-data frame comes.

## Q5: typed lines from the starter

| File | Level 1 | Level 2 (from level 1's reference and stubs) |
|---|---|---|
| `src/tk_frame.c` | about 80 | about 8 |
| `src/turnkeeper.c` | about 60 | about 125 |
| sum | about 140 | about 135 |

## Level 1's wrong rows at level 2

All 20 are caught on every seed (the hub model flown with a level 2 node and each mistake).
