# CAN hub probe (Renode 1.16.1 `CAN.STMCAN`, Zephyr 4.4.1 `st,stm32-bxcan`, stm32f4_disco)

Two STM32F4 machines on one `CreateCANHub`, the same firmware ([node/src/main.c](node/src/main.c)).
Every 100 ms each sends on `can1`: standard id 0x10 (DLC 1), extended 0x12345 (DLC 8), extended
0x10 (DLC 2, must match no filter) and, by role word bit 8/9, a standard 0x7FF RTR frame or a
DLC-0 data frame. Three filters with their own index in the callback's user data: A = standard
0x10, B = extended 0x12345, C = standard 0x7FF. Each `.resc` writes MCR = 0x10000 to both
controllers after `LoadELF` (the INAK/SLEEP init workaround from task 10).

```bash
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware factory/spikes/can-probe \
  --firmware-path /work/p --cpu 2 --mem 2Gi --id <id> --env "RESCS=plain rtr dlc0" --cmd 'bash /work/p/run.sh'
```

## Results (2026-12-14, runs cz-can-probe1..3)

1. **A frame with no data bytes kills Renode.** RTR frames and DLC-0 data frames both end the
   run with `NullReferenceException` in `CANMessageFrame.ToSocketCAN`, called from
   `CANHub.Transmit` (it builds a SocketCAN copy for logging and catches only
   `RecoverableException`). Cause in `STMCAN.cs` (renode-infrastructure add012af, the commit
   Renode v1.16.1 pins): `CANMessage.ExtractDataRegisters` allocates `Data` only when
   `DLC > 0`, so a zero-length frame carries `Data == null`. Serial execution on or off makes
   no difference. This is the crash task 10b reported.
2. **Filter callbacks get the wrong frames.** With DLC >= 1 only (run `plain`): 40 frames sent
   per node, no send errors, state error-active, TEC/REC 0, no frame received by its own
   sender, the extended-0x10 frame correctly dropped; but the standard 0x10 frame arrives at
   **filter B's** callback (extended 0x12345) and filter A never fires
   (`WRONG filter=1 id=0x10 flags=0x0 dlc=1`). Zephyr dispatches on the filter match index
   (FMI), so the model reports an FMI that points at the extended filter. Also in
   `FilterBank.MatchMessage`, the 16-bit id/mask loop is `for (i = 0; i < numOfFilters / 2;
   i += 2)`, which checks only the first of a bank's two 16-bit filters.
3. First frame at the receiver 300 us after boot; the four `can_send` calls of one period take
   0 us of firmware time (no bit timing).

Workarounds until the model is fixed: send no RTR or DLC-0 frames; register every filter with
one callback that dispatches on `frame->id` and `frame->flags` itself.
