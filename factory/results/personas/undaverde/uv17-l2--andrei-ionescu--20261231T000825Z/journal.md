# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter first: main.c, cfg.h, corridor.h, control.c, seq.c, plan.c, rs485.c. Then skimmed problem.md. Level 1 code is already there; I need frame.c and the level 2 control loop. CRC-16/CCITT-FALSE with 0x1021/0xFFFF, frame_parse checks length and CRC, plan_decode derives cross_ms from cycle-main-800. In control.c I added a byte accumulator and frame parser, ignore bad CRC/foreign addresses, track SYNC corridor time, align MAIN green in PH_WAIT_ALIGN at startup, shorten/lengthen the final all-red by up to 6 ms to slew the cycle toward the grid, and latch a fault into PH_FAIL_FLASH until an addressed RESET restarts the startup sequence.

Before run 1: expect build and host tests to pass, maybe some checks fail around slew or fault timing. Confidence 4/5, frustration 1/5.

## Block 1, run 1 (~min 26)
Result: all 34/34 points, 17/17 checks passed on the first run. Grid error 2.80 ms, slew 2.00 ms, holdover 2.40 ms in silence, fault flash 1.0 ms after the fault. No hints needed.
Feeling: confidence 5/5, frustration 2/5. The logic worked first try, but waiting 3 minutes for the twin on a Saturday hackathon felt slow compared to Keil/CubeIDE debugging on a real board.
Next: done, writing feedback.

BLOCK DONE