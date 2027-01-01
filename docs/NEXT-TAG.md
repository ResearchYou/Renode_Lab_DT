# For the image after tm16

1. Run A of level 2 may use 310 s, three times the 103.1 s of `polling` on labkit 1.9.0. On `tm16` the same row needed 111.3 s
   at seed 2: 340 s (three times, up to the next 10 s), in the statement, `budgets.json` and the grader. Nothing came near: the accepted
   row ended at a third of its budget.
2. labkit 1.15.0, which judges a loop of resets that begins inside a slice.

From the round `tm16-l1` (six of six passed, five at the first judged run, 23 to 60 minutes):

3. The starter's `tm24.c` includes `tm24_regs.h`. It includes only `tm24.h`, and two of six lost their first build to an
   undeclared register name.
4. The statement says what a soft reset sent while the chip still loads its PROM does (nothing, like every write in the
   first 200 ms) and that waiting for CHIP_ID before the first one is allowed. Two of six had to find it in section 10.
5. The line-values text names the instant of the raw frame that T belongs to. Two of six asked.
6. One line beside the datasheet's formulas: `>>` on a negative `int64_t` is arithmetic on this compiler.
