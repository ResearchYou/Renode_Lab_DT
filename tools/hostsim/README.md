# Host simulation of the five nodes

Runs the real node programs (plant, network, HMI and the participant's two channels) on the
host, without Renode, Zephyr or a cross compiler, and judges the logs with the real
`trusted/tools/validate.py`. It exists so that a change to the plant, the operator, the plan or
a check can be tried against the reference and every mutant before any cluster time is spent.

**It is not the grader.** There is no Cortex-M4 code, no UART peripheral and no interrupt
latency. A verdict from here is a prediction; `trusted/tests/mutations/EXPECTED` says which rows
were measured in Renode.

How it works: `zshim/` stands in for the Zephyr calls the nodes use, `hostsim.c` runs each node
as a coroutine on one virtual clock and carries the UART bytes between them, and `hostsim.py`
builds the nodes, writes the plan words where the Renode scripts write them, runs segments P, N
and E, runs the native suite and then the validator. The channels are compiled with `__arm__`
defined and the native suite without it, so a "right on the host, wrong on the target" patch
behaves here as it would in a real run. Sleeps and timers end on the 500 us Zephyr tick (a
timeout ends on the first tick at or after its expiry, not one tick later), and trusted n2's
work loop starts 1 ms in as Zephyr boot leaves it in Renode (its first INPUT is at 9.000 ms,
not at 8.000 ms); the 4 ms scan and 8 ms INPUT grids then have the board's phase, which the
three boundary rows of ps20 (clim10, vlim20, wd20) depend on.

    export PYTHONPATH=<labkit directory>
    python3 tools/hostsim/hostsim.py reference/firmware --seeds 1-10 --phases 0,3700
    python3 tools/hostsim/matrix.py --seeds 3,8,14 --expected all

`--phases` starts channel B that many microseconds late: a cheap way to see how much a limit
depends on the relation of the two scan clocks. Exit code: 0 all checks pass, 1 a check failed,
3 the simulation could not run. Test: `python3 -m pytest tools/hostsim`.
