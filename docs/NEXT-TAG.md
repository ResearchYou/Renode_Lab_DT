# For the image after mt10

1. Level 2 says "the reference has needed up to 32 s" of the emulator's processor; on `mt10` it needed 33.1 s at seed 1. Say 35 s.
2. labkit 1.15.0 with the reset macro and the rows `loop_late` and `reset_loop_late`, which no matrix of SteadyCut has flown yet.
3. A program that plays the printed plan (contract rule 10d).
4. The processor's instruction count starts again at zero at a reset, and the `LOAD` lines of `MotorPlant.cs` carry it as it is: a program that never
   sleeps and resets itself once shortly before the last `LOAD` line passes the check of the processor's idle time. TurnKeeper's
   `BusPeer.Load()` adds up and counts an interval with a reset in it as busy from end to end; do the same, with a row (`reset_hides_loop`).
