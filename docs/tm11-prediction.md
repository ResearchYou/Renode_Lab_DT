# tm11: prediction of the four `run-completes` rows, written before any pod of tm11

Images `tidemark:tm10-l1`, `tm10-l2`.  Seeds 1 and 2.  `LIMITS` (`trusted/tools/grade.py`), run A:
level 1 60 processor s / 400 wall s, level 2 140 / 600; output limit 64 MiB (`labkit.resc`); row
timeout 900 s.

Both loops start where the reference has just read CHIP_ID 0x24, a point every run reaches:

- `spin_spi`: `for (;;) { read_reg(TM24_REG_ID, &id, 1); }`
- `uart_flood`: `for (;;) { tm24_print("DBG waiting for the chip\n"); }`

Every row, both seeds: verdict `fail` (not void, no row timeout), exit 1, failed set
`run-completes` only (run A is stopped, the other run checks are "not run", the pure functions are
unchanged so `host-tests` passes).

## Arithmetic (estimates, not measurements)

Measured base rates (tm10, run A): a loop on the uptime costs 28 to 31 processor s per 10 virtual s
at level 1 and 75 to 83 per 30 at level 2 (about 2.7 per virtual s), so a loop that only executes
instructions stays inside the budget.  These two loops have to be stopped by what each iteration
makes the emulator do.

`spin_spi`, one iteration = one 2-byte frame: 6 lines of the chip log, about 210 B; 15 us virtual
(a 2-byte frame of tm09's log spans 5 us of CS alone); 100 processor us (chip select and SPI
register accesses and 6 flushed log lines; 40 to 190).  64 MiB / 210 B = 320 000 frames =
4.8 virtual s = 32 processor s (13 to 60).  Stopped by the **output limit** at both levels, not by
the budget.  Wall of run A about 35 s; row (build, host suite, run A) 60 to 100 s.

`uart_flood`, one iteration = one line of 25 characters: 33 B of `uart.log`; 15 us virtual;
70 processor us (25 character writes and the line hook).  Per virtual s: 67 000 lines, 2.2 MB,
4.7 processor s.  Level 1: the **budget**, 60 processor s at about 13 virtual s, is close to the
10 s run A: with these figures it would use 47 s and complete, so this is the doubtful row; I expect
the hook to cost more than assumed and the budget to stop it, row 90 to 120 s.  Level 2: the
**output limit** at about 29 virtual s or the budget at about 30, both close to the 30 s end;
I expect a stop (limit or budget), row 120 to 180 s.

Row timeout: the worst a row can take is build and host suite (about 40 s) plus the wall limit of
run A (400 / 600 s), under 900 s.
