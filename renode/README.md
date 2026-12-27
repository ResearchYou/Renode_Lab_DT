# TimeCage in Renode

One STM32F4 Discovery board runs your scheduler. The oven bench is a model of the grader at
`0x50000000`; the given `src/cage.c` is the only way to it, and its command interrupt is line 62.
USART2 is your console: the report shows it. The model, the run script and the log belong to the
grader. Nothing in this directory changes the grade.
