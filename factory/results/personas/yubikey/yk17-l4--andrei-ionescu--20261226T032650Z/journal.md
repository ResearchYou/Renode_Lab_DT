# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 12)
Read the starter code first: it is a normal bare-metal token with a flash record driver already written. Then skimmed problem.md. The level 3 code keeps everything in sector 1 and erases it at boot and when full, which is obviously the weak point: a cut during that erase leaves no valid record. The task says sectors 1 and 2 are both mine, so I will use them as ping-pong logs (source: problem.md "The task" and "What a power cut leaves in the flash").

Changed persist_state/restore_state: scan both sectors for the newest valid record, append to a blank slot in its sector, and only erase the other sector when the current one has no blank slots left. At boot I no longer erase/rewrite the sector that holds the newest record; only if there is no valid record do I clear the empty state and erase sector 1. I also added a full-sector blank check so an interrupted erase gets redone instead of writing into a half-erased sector. Also fixed empty-state RAM to zero explicitly.

Expect: all 16 checks green, or at least the cut/erase checks. If something is wrong it will probably be my erase policy or the empty-state boot path.
Feeling: confidence 4/5, frustration 1/5. The protocol is given and the flash helpers do the ugly part; I just need the sector state machine right.
Next: run the twin and read the check table.

## Block 1, run 1 result (~min 16)
Result: 16/16 passed on the first run. All cut checks, ALWAYS_A_COPY, FLASH_PROGRAM and FLASH_WEAR are green. The UART did print "TOKEN: FLASH WRITE FAILED" several times around the simulated cuts, but those are the torn writes/erases being interrupted, and the reboots recovered with the right counters and replays refused.
Feeling: confidence 5/5, frustration 2/5. Good result, but the Renode run took long enough that I would not want to debug this by trial and error. The UART log is noisy and "FLASH WRITE FAILED" during a cut is misleading at first glance; my STM32 debugger flow would have shown me the flash contents immediately. Still, the checker is clear and the ping-pong sectors worked as expected.
Next: done, unless the feedback form asks for more detail. No hints needed.

BLOCK DONE