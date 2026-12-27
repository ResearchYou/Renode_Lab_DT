# tc07 prediction (before any pod and any change to `cage.py`)

Seen before writing: the tc06 report and tables, and the first lines of one level 3 log
(`tc06-p2` seed 524), where a step that holds a tick looks about 64 us long against 50.

- **Supervisor cost per tick** (level 3 tick step minus level 2 tick step): 8 us, between 6 and
  12 us, so 1.2 to 2.4 % of the processor.
- **Level 3 with `SLACK_L3` 0.66**: twin worst completion over deadline 0.72 (0.70 to 0.73); the
  host model with the cost gives its seed within 0.01 of that.
- **New cuts**: no level 3 mutant row changes the share of its named check (all stay at 1.000,
  `tick_charge_plus_one_tick` stays about 0.82, moved by the draw by at most 0.03).
- **Q3**: the kernel patch moves no measured quantity of the reference by more than 2 us. The
  handler-reading variant fails on 23 of 23 seeds, stopped at its first handler run, with every
  check but `analysis` and `run-completes`.
