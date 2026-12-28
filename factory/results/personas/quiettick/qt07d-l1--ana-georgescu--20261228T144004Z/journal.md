# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md and all given files once. Pure functions: standard CRC-8 poly 0x07 init 0, LE parsing/building, grid_next floor math. For app I use ISR capture of bytes/pulses, a k_msgq of parsed requests, and the main thread blocked on k_msgq_get with timeout to the next grid tick; temp read at t0+n*period. No busy loop. Notes on realism: meter_start() returns k_uptime_ticks()+2 ticks (1 ms) after START, so the first grid point is in the future; the ticking (non-tickless) kernel alone is quoted ~306k instr/s, close to the 600k budget — on a real nRF52 I would enable tickless idle. Also, uart_poll_out in meter_send busy-waits ~955 us for an 11-byte answer at 115200, so I keep it out of the ISR and in the thread. Let me compile/test natively first.

Doing: wrote meter_pure.c and app.c.
Expect: check shows host tests green and firmware builds.
Result: check green, 20/20 host cases, firmware compiles. Run the twin at seed 1 to see the timing checks.
Feeling: confidence 4/5. Code looks clean; only worry is timing/instruction budget and request bursts vs. grid reads.

## Block 1, run 2 (~min 25)
Result: all 10 checks PASS on seed 654240173, score 21/21, verdict pass. Metrics: answer latency 21 us, grid late 500 us (one tick), idle 307095 instr/s vs 600000 limit, busiest 100 ms window 45008 instructions. No hints needed.
Mentor notes (realism):
- The starter interface is clean and idiomatic for a simplified Zephyr app. However, `meter_start()` returning `k_uptime_ticks() + 2` is a bit synthetic; a real board would latch a timer capture or use a monotonic compare. Still, it correctly forces students to use absolute-time scheduling.
- The 500 us wake-up lateness with the 2000 ticks/s (500 us) tick is realistic tick jitter; it fits the [-600, +2000] us grid window, but students who compute the grid from `k_uptime_ticks()` after the read instead of tracking the absolute grid will accumulate one-tick errors and fail. Worth explaining in the lab.
- A ticking kernel at 307k instr/s is only 2x below the 600k limit; students who poll every ms or leave a busy loop will blow it. The statement's "empty for(;;); looks asleep here" caveat is important — on real hardware it would not sleep. In this STM32F4/Zephyr setup, `CONFIG_TICKLESS_KERNEL` being locked off is also a bit unrealistic for a battery logger; on nRF52/NORDIC I enable tickless idle by default. Level 1 could mention why tickless is not allowed.
- `meter_send` uses `uart_poll_out`, which busy-waits ~955 us per 11-byte answer at 115200. That's realistic for a simple driver, but it means answering from the ISR would block for almost a millisecond; a work/queue thread is the right Zephyr pattern and the deadline (2000 us) makes that subtle. Students may answer in the ISR and get away with it here, but on hardware it would be poor practice.
- The pulse register holding 15 and clearing on read, with level-line masking, is realistic. The trick of taking pulses in the ISR and only snapshotting the total when answering is a good learning point; students may try to defer the take to a thread and lose pulses in a burst.
- `meter_crc8` and frame tests are well specified and unambiguous.
What students will struggle with: tick vs. absolute time for the temp grid; avoiding polling and using a blocking timeout; request bursts during a temp read; deferring `meter_send` out of ISR context; trusting `meter_grid_next` strict-later semantics. Overall the level is realistic and well calibrated; I would explain tickless idle vs. the model's idle instruction metric and the fixed 500 us tick before letting students loose.

BLOCK DONE

