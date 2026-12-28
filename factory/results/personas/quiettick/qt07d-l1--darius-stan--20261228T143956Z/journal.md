# Journal of Darius Stan

## Block 1 (~min 0)
Skimmed problem.md for the examples table first, like a CF statement. Saw they want pure functions in meter_pure.c; did those like exercises. Wrote CRC-8 loop, parse (check SOF, command 1 or 2, CRC), build answer little-endian, grid_next with integer division.
Feeling: confidence 3/5. It's just Python-ish logic so far. The app.c hardware part looks scary. Still don't really get "ticks", interrupts or how k_sleep works.

Ran `check` (not the twin). First it complained I typed over the block allowance, had to shorten my code and leave meter_grid_change empty (it's level 2 anyway).
Result: 20 of 20 sample tests PASS. Cool.
Feeling: confidence 4/5 for the pure part, 2/5 for app.c.
Next: read app.c / meter.h and try to figure out what wakes the firmware — probably need to use the callbacks. Also type less per block, apparently this block already cost 38 minutes.

## Block 2, run 1 (~min 38)
Took hint 1 (it says read the log before writing code). Read meter_io.c to see what functions do. The pules callback runs in interrupt and masks the line until meter_pulses_take unmasks it.
Doing: run the empty starter just to see the log format and what fails.
Expect: build ok, pure tests pass, app checks all red, lots of REQ lines no ANS.
Feeling: tired, confidence 2/5. This callback/thread stuff is new.
Next: read peer.log.

## Block 2, run 2 (~min 78)
Read peer.log: only MODEL, SAMPLE and REQ lines since my app never called meter_start or answered. Saw request bytes 87 us apart.
Wrote app.c from the meter_io.c example: pulse callback adds meter_pulses_take() to total; byte callback collects 7 bytes, parses and queues request, gives semaphore; main loop sends answers, wakes at next grid tick to read temperature, otherwise k_sem_take with timeout.
Ran `check`: compiled, 20/20 pure pass. Had to squeeze lines to fit 40-line allowance again.
Doing: run the twin.
Expect: requests answered, temp read roughly on grid, maybe timing/pulse bugs.
Feeling: confidence 3/5. Not sure ticks and interrupts behave like I think.
Next: read report.

## Block 2, run 2 result (~min 78)
Result: ALL GREEN! 21/21 points. answers, deadline, pulses, temp value, temp grid, idle all passed.
Feeling: confidence 5/5, happy. Still not 100% sure why it worked first try, but the report says pass. "cool sim tho". Pure C logic was fine once I copied the callback pattern from meter_io.c. The ticks/timing was the scary part but k_sem_take with a timeout did the job.
Next: done, session passed.

BLOCK DONE