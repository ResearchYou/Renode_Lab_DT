# tl02 prediction (written before any change to meter.py or SPEC.md)

- R8, level 2 idle limit: 11 000 -> **18 000** instructions a second (a 50 ms timer with reads at
  the shortest period, about 11 900, accepted; a 20 ms timer, 24 450, rejected).
- R9, cost a pulse: 4000 -> **6000**, and `printk_per_pulse` leaves the required rows: no print a
  student would write lands 25 % over a limit that accepts a work item per pulse with a print 25 % under.
- Of the 49 mutant rows (18 at level 1, 31 at level 2), **1** is no longer caught on every seed once
  the measured costs are in and no limit is changed: `printk_per_pulse` at level 2 (share 0).
