# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the problem statement once from top to bottom. There is a lot: frames, CRC, corridor grid, faults. I recognise the CRC thing only by name from nowhere really. Section 3 gives the polynomial and start value and the check value 0x29B1, so I copied that algorithm (shift and XOR 0x1021 when top bit set).
I wrote frame.c with crc16_ccitt_false and frame_parse checking length and CRC (source: problem.md "Frames").
Expect: host tests for frame.c should pass. Let me run check before trying the big run.
Feeling: confidence 2/5, nervous 3/5. Nu stiu if restul cablului din control.c o sa fie greu.

## Block 1, check 1 (~min 6)
Result: check says "tests: 9 cases, 0 failed". Good, the CRC and parser work first try (surprising).
Next: I still need to do the actual level 2 control loop: frames, SYNC clock, grid alignment, holdover, fault flash, reset. I am at the typing pace for this block, so I'll stop here and read control.c/rs485.c again next block.
Feeling: confidence 3/5, relieved 3/5.

## Block 2 (~min 26-50)
Doing: added the bus frame buffer and SYNC/RESET handling to control.c, plus a corridor clock offset that is slewed with slew_ppm (source: problem.md section 2 and R9/R13). I have not yet switched the phase timing to the corridor clock or added the fault flash and grid wait, so it is only half wired.
Result: did not run the twin yet, code is incomplete. I noticed a bug already: in RESET I used cn before computing it (it's assigned after the bus loop).
Feeling: confidence 2/5, a bit overwhelmed 3/5. Mult cod de scris.
Next: wire PH_WAIT_ALIGN, use cn for phase timing, add fault handling, then run.

## Block 3, before run 1 (~min 40)
Doing: switched all phase/pedestrian timing to the corridor clock cn, added PH_WAIT_ALIGN before the first MAIN green, read the fault line and switch to PH_FAIL_FLASH until RESET (source: problem.md R1, R9, R13, R14). Also fixed cn order so RESET uses a valid cn.
Expect: build and host tests pass (check says 9/0). Twin: probably some checks pass, maybe corridor timing or fault flash still has a bug.
Feeling: confidence 2/5, anxious 3/5 about the first real run.

## Block 3, after run 1 (~min 44)
Result: 34 of 34 points, all 17 checks pass on the first twin run! Even fail-safe-flash and green-wave are green (band 0.999).
Feeling: confidence 5/5, very relieved 1/5. I did not expect it to work first try; most of the work was understanding the frame format and that the phases should be timed on the corridor clock, not the local one.
BLOCK DONE

