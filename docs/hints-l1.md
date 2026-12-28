# StackWatch level 1: hints, from orientation to the last detail

## Hint 1
(all checks) Run `bash firmware/tests/run.sh` first. Until it is green the grader does not fly the
run at all. Then fly seed 1 and read `bench.log` from the top: what did your firmware do at each
`BOOT` and after each `INJECT`?

## Hint 2
(`host-tests`) A record is nine words in the order of the statement's table. Write the check value
last, over the eight words before it. Zephyr already has a CRC-32 (`zephyr/sys/crc.h`); it takes
bytes, so give it the size in bytes.

## Hint 3
(`host-tests`) Zephyr declares a `crc8()` of its own with another signature. Call your own function
something else, or the build fails.

## Hint 4
(`boot-report`) Read the whole ring from the store, find the newest valid record and send the
39 bytes before you do anything slow. With no record the second byte is 0 and the words are zeros.

## Hint 5
(`safe-state`) The fatal error hook runs about 150 us after the fault. A store write takes about
523 us. Which of the two things the hook must do can wait?

## Hint 6
(`record-written`) Returning from the hook is not an option, and neither is anything that needs an
interrupt to make progress. After the last word there is nothing to do but to rest until the reset.

## Hint 7
(`record-content`) The hook gets a pointer to what the processor stacked. The program counter and
link register are there; so is the status register, whose low nine bits say whether the fault
happened in an exception handler. The hook's first argument says whether it was a panic.

## Hint 8
(`ring-sequence`) The next number comes from the newest valid record in the store, not from a
variable: RAM is filled at every reset. A slot that holds no valid record is the best place to write;
if all four are valid, the oldest goes.

## Hint 9
(`restart-hold`) "Acknowledged" must survive a reset too. Keep the number of the newest record that
was acknowledged in a word of your own (64..127). At boot the pump waits if the newest record's
number is larger than that.

## Hint 10
(`quiet-life`) A healthy life must write nothing into the record slots and must not turn the pump
off after it was turned on. Check what your boot path does when there is nothing to report.
