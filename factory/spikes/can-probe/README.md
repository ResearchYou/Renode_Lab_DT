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

## The fixed model ([model/LabSTMCAN.cs](model/LabSTMCAN.cs), runs cz-can-model1..7)

A renamed copy of the stock model compiles at run time (`include @.../LabSTMCAN.cs`) and
replaces both controllers through a copy of the board `.repl` whose `stm32f4.repl` says
`CAN.LabSTMCAN` ([model/run-model.sh](model/run-model.sh) builds that copy). Five fixes:

| # | Stock behaviour | Fix | Shown by |
|---|---|---|---|
| 1 | `ExtractDataRegisters` leaves `Data` null at DLC 0: RTR and empty frames crash the hub | always `new byte[DLC]` | model1: rtr and dlc0 runs finish |
| 2 | `CAN_RDTR` is built in the constructor, before matching sets `FilterMatchIndex`: FMI is always 0, so Zephyr calls filter 0's callback for every frame | regenerate RDTR after a match | model3 logged FMI 7 for the 0x10 frame; model4: A and B exact |
| 3 | 16-bit id/mask loop `i < numOfFilters / 2` checks one of a bank's two filters | `i < numOfFilters` | model4/5 |
| 4 | 16-bit banks read id and mask halves swapped, and RTR/IDE bits swapped (ST: id 15:0, mask 31:16; RTR bit 4, IDE bit 3) | swap both | model5: 0x7FF no longer hits A; model7: RTR frames reach C with `CONFIG_CAN_ACCEPT_RTR=y` |

| 5 | filter numbers run on across all 28 banks, so CAN2's first filter reports FMI 28 (Zephyr, like the hardware, counts CAN2's filters from its start bank `CAN2SB`): the index is past Zephyr's callback tables, the CPU jumps to 0, and under serial execution `RunFor` never returns while memory grows (the CAN2 hangs and OOMs of task 10d) | FMI minus the number of the first filter at `CAN2SB`; the priority sort keeps the global numbers | can2-init3 (abort at PC 0, killed at 300 s, 5.4 GiB) -> can2-fmi3 |

With the model: every filter receives exactly its frames (A=B=C=10 of 10, nothing
misrouted), the extended 0x10 frame matches no filter, RTR frames are dropped by default as on
silicon (Zephyr sets the RTR mask bit unless `CONFIG_CAN_ACCEPT_RTR=y`), and DLC-0 frames
arrive. The MCR=0x10000 init workaround is still needed (not fixed in the model).

Without the model: send no RTR or DLC-0 frames, and register every filter with one callback
that dispatches on `frame->id` and `frame->flags` itself.

## Both controllers of one STM32F4 ([can2/](can2/), runs cz-can2-init3, cz-can2-fmi1..3)

n0 sends standard 0x300 on `can1` every 10 ms (hub `busA`); n1 forwards each frame from its
`can1` callback to its `can2` as id + 0x100 (hub `busB`); n0's `can2` receives it. Same
`model/LabSTMCAN.cs`, MCR=0x10000 on both controllers, serial execution on.

```bash
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware factory/spikes/can-probe \
  --firmware-path /work/p --cpu 2 --mem 2Gi --id <id> --cmd 'bash /work/p/can2/run.sh'
```

- With fix 5 (cz-can2-fmi3): both controllers init, filter, start error-active on both nodes;
  `END n0 rx_c2=100`, `END n1 rx_c1=100`: 100 of 100 frames cross can1 -> gateway -> can2.
  1.2 virtual s in 5.3 wall s including boot, 0.72 GB peak.
- Without it (cz-can2-init3): n0 aborts at PC 0 on its first `can2` frame (`Message on
  filter_id 28`), `RunFor 0.3` had not returned after 300 wall s, 5.4 GiB peak.
- A gateway must not call a blocking `can_send` (NULL callback) inside the RX callback: it
  returns an error there even though the frame goes out (`fwd_bad=100`). Forward from a thread
  or pass a TX callback.
