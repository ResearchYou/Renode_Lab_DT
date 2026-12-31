# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, all four source files, corridor.h, tests, RS-485/main harness.
The level-2 loop is clean: disciplined clock, WAIT_ALIGN, holdover, fail flash. I'll add
plan_decode (BE payload, cross = cycle - main - 800), PLAN frame buffering with switch on
the AR_CROSS->MAIN boundary + all-red WAIT_ALIGN to the new grid, and preemption by holding
the commanded green with the opposite green cut at 1300 ms, then yellow/all-red, RELEASE
sets a realign flag that cuts both greens and waits for the grid. Ped clearance held through
all-red if needed. Note: the twin's 1 ms C loop and 50 ms flash are plausible; I'll check
whether the 1 ms absolute-sleep loop really holds timing without jitter.

Expect: host plan_decode test green; twin may expose subtle R6/R12 timing.
Result: check passed all 10 host cases (typing 96 lines, block charged 24 min).
Next: run the twin once to see the graded behaviour.

## Block 1, run 1 (~min 24)
Doing: first twin run of plan_decode + plan change + preemption + release realign.
Expect: host tests green already; frame/plan/preempt checks at least partially green.
Feeling: confidence 3/5, sceptical about exact timing windows in the twin.
Result: 39/39, all 19 checks green on the first run (preemption commanded green in 1037 ms, back on grid at 0.660 of two cycles; plan change new plan at 0.367 of two cycles). No hints used. Timing error of the 1 ms loop on the twin is ~1 ms, so the 5 ms/15 ms guards have plenty of margin. The twin even showed min green 1299.2 ms, matching my 1300 ms cut.
Realism notes for mentors: (1) the twin's 1 ms absolute-sleep loop in Zephyr behaves suspiciously crisply (~0.6-1.2 ms error) because Renode locks SysTick to virtual time; on an nRF52/STM32F4 with real crystals and tickless kernel disabled, expect tick jitter and several ms of drift; the 5 ms grid tolerance would be tighter in reality. (2) The 50 ms flash toggled by a 1 ms loop is fine, but polling the bus/buttons in the same loop is not idiomatic Zephyr; students familiar with Zephyr will want k_work/k_timer or a dedicated phase timer, and may misread seq_step as an event handler. (3) The pure seq_step lacks a way to signal a preemption hold or ped-in-progress, so students must either wrap it with large durations (as I did with HOLD_MS=0x7fffffff) or bypass it; the fact that the huge-duration trick works is a bit of a lab artifact. (4) RESET is accepted in normal operation too, not only after a fault; students may find valid mid-run RESET frames confusing if the brief says only damaged/foreign RESETs appear mid-run.
Students will struggle with: cycle-boundary plan switch vs the two-new-cycle deadline (especially if old cycle > new cycle), holding a pedestrian clearance through all-red before a preempted MAIN green, and the difference between "back on the grid" and merely resuming the sequence. The preemption/release interaction with R5/R9 windows is the subtle part.

BLOCK DONE