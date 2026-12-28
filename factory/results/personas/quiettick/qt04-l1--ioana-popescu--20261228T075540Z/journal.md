# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the problem once. I know C pointers and structs, but CRC and Zephyr threads are new.
Plan: first make the pure functions pass the host tests (`check`), then think about app.c.
Did the CRC loop from the polynomial 0x07 described in problem.md "Frames", and the
little-endian packing from the frame table. Expect the host tests to pass.

## Block 1, check 1 (~min 12)
Result: 20 of 20 cases right! Pure functions done.
Next: wrote down the wake sources: pulse ISR (take pulses immediately so the 15-entry
register doesn't overflow), byte ISR (assemble 7-byte request and answer right away to
meet the 2000 us deadline), and a sleep until the next grid instant for temperature.
I don't have typing allowance left in this block for app.c, so I'll write it next block.
Feeling: confidence 3/5, happy about the tests but still unsure about Zephyr sleep APIs.

BLOCK DONE

## Block 2, start (~min 24)
Wrote app.c: pulse ISR adds meter_pulses_take() to a counter, byte ISR assembles the
7-byte request and calls meter_build_answer/meter_send when the CRC is right, and the
main thread sleeps until K_TIMEOUT_ABS_TICKS(grid_next) then reads temperature.
Expect: build and answers should work, but not sure if meter_send is safe inside the
UART interrupt or if the grid sleep lands on time. Running the twin now.

## Block 2, run 1 (~min 27)
Result: everything passed! 21/21 points, 10/10 checks: build, host tests, answers,
deadline, pulse count, temperature value, temp grid, idle cost, trusted inputs, run
completes. I was surprised it worked on the first full run, especially meter_send in
the byte interrupt and the absolute-tick sleep.
Feeling: confidence 5/5, relieved and happy. Next: write feedback and stop.

BLOCK DONE