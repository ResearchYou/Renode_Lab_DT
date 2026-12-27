# tc08: predictions, written before any run and before any change to `cage.py`

| quantity | predicted |
|---|---|
| B with the limit at the budget, twin, new draw: steps short, max | 7 (6..8) |
| the same: seeds of 23 it passes | 23 |
| model, base 1, `cut_a_tick_early`, share of `budget-cut` | 1.000 |
| model, base 1, `cut_two_ticks_early`, share of `budget-cut` | 1.000 |
| model, base 1, `tick_charge_plus_one_tick`, share of `budget-cut` | 0.05 (below 0.2): it moves to `MARGINAL_L3` |
| level 3 reference on the twin, worst completion over deadline | 0.64 (0.62..0.66) |
| level 3 reference, smallest margin of all | about 35 %, completion over deadline |
| levels 1, 2 on the patched kernel against tc05 | completion <= 0.0002; early <= 20 us; latency and idle <= 60 us; overrun report <= 20 us; miss report <= 2 us; lower steps 0; every verdict the same |

**Q1, before looking.** The added test cannot cost 60 us itself. Predicted: it shifts the code by a few
instructions, so an event close to a tick or to a step's end falls on the other side of it; one release's
latency then changes by up to a step or a handler, and the reported worst (a maximum over releases) jumps.
