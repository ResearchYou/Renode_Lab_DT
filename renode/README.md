# StackWatch in Renode

One STM32F4 Discovery board runs your firmware. The pump, the store that survives a reset, the
jobs your workers are given and the thing that makes them die are a model of the grader at
`0x50000000`; the given files under `firmware/src` are the only way your code has to it. Your
console output is not graded.

**Your own run** (`./run.sh run --rm -e SW_SEED=1 digital-twin`, or the Run button) builds your two
files, runs the host suite and flies one run of the level's plan at seed 1, so that two runs of one
firmware can be compared. `-e SW_SEED=<n>` flies another seed (without it a seed is drawn),
`LAB_LEVEL=2` picks level 2. The run prints where its files are: `/workspace/output/bench.log`
(in the IDE: `challenge/output/bench.log`) and `store.txt`, the store's 128 words at every reset,
one line a reset. The grade of an evaluation uses a seed you do not know.

Nothing in this directory changes the grade.
