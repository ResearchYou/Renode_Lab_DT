# TurnKeeper in Renode

One STM32F4 Discovery board runs your node. Every other station of the bus, the station that asks
for values, the sensor registers and the report queue are a model of the grader on USART2 and at
`0x50000000`; the given `src/tk_io.c` is the only way to them. UART4 is your console: the report
shows its last lines.

**Your own run** (`./run.sh run --rm digital-twin`, or the Run button) builds your two files, runs the
host suite and flies the level's run at seed 1, so that two runs of one firmware can be compared.
`-e TK_SEED=<n>` flies another seed, `LAB_LEVEL=2` picks level 2.
The bus log of the run is `/workspace/output/bus.log` (in the IDE: `challenge/output/bus.log`); the
run prints this path. The grade of an evaluation uses a seed you do not know.

**Quick checks without simulation:** `bash firmware/tests/run.sh`.

Nothing in this directory changes the grade.
