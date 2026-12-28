# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 1)
Read the starter first, then the problem. It is a Zephyr STM32 job scheduler, four threads, DM priorities. The pure functions were easy: release n runs under mode_period when n*period is a multiple of mode_period; the window is a sliding list of timestamps. Host check passes all examples.
For the firmware I kept one thread per job, absolute sleeps to the normal grid, and check release_owed at each grid tick according to the emergency flag. Budget cut is just counting completed steps: after budget_steps returns with CAGE_MORE I call cage_overrun and drop the release; if it spins inside the budget my thread will hang, let's see. Miss report after completion if now past deadline. Emergency flag set in the IRQ on command 1, cleared with the window on command 0, and set when k overruns fit in the window. Analysis loop is still the level 1 starter.
Expect: build and host tests green; some bench checks may fail on mode change, spin or miss. I want to see the report log first.
Feeling: confidence 3/5, annoyed that there is no west toolchain here, just black-box run-twin. Next: run-twin and read logs/run-01.log.

## Block 1, after run 1 (~min 21)
Result: all 15 checks green, 34/34, both seeds. Host suite 68/68. The step-count budget cut worked; never hit a spin because the cut happens right after the budget-th step returns CAGE_MORE. Emergency flag/latch and window reset behaved on both runs. Analysis loop from the starter was accepted.
Feeling: confidence 5/5, satisfied. The black-box loop is fine, though I would prefer normal Kconfig/west/build output and a debugger for real work. Next: nothing left, task passes.
BLOCK DONE

