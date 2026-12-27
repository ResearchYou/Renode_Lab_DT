# QuietTick in Renode

One STM32F4 Discovery board runs your logger. The gas meter, the temperature sensor and the
concentrator are a model of the grader at `0x50000000` and on USART2; the given `src/meter_io.c`
is the only way to them, and the pulse line is interrupt 62. UART4 is your console: the report
shows its last lines.

**Your own run** (`./run.sh run --rm -e QT_SEED=1 digital-twin`, or the Run button) builds your files, runs the
host suite and flies the level's run at seed 1, so that two runs of one firmware can be compared.
`-e QT_SEED=<n>` flies another seed (without it a seed is drawn), `LAB_LEVEL=2` picks level 2.
The run's log is `/workspace/output/peer.log` (in the IDE: `challenge/output/peer.log`). The
grade of an evaluation uses a seed you do not know.

Nothing in this directory changes the grade.
