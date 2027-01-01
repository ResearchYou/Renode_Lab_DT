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

From the round `tm16-l2` (six of six passed, two at the first judged run, 16 to 66 minutes):

7. Four of six lost their first run to the starter's single read of CHIP_ID: the chip still boots (R13), the firmware stops with FAULT ID
   and every later check is "not judged". That is the lesson of R13 and stays; the failure's text says in words that the chip
   answers 0xFF while it boots and that the read is to be repeated, and how many checks could not be judged because of it.
8. Datasheet section 8 and `tm24_fifo_times` use one name for two instants: the "general rule" counts from the interrupt, `t_wm_ms`
   is when the newest sample was complete. One sentence in each that names the other.
9. The statement gives the tolerance of T (1.5 ms) and the time to drain the FIFO (5 ms), which so far stand in the report only.
10. Whether the STATUS write that clears POR_SEEN counts as a configuration write for the check on a damaged PROM.
