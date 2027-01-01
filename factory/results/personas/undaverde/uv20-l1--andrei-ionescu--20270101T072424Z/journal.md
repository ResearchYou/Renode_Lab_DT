# Journal of Andrei Ionescu

## Block 1 (~min 0)
Read the starter files first, then skimmed the problem. Standard embedded state-machine stuff: pure helpers in seq.c/plan.c and the control loop in control.c. Wrote clearance (width/12 rounded up), the six-phase sequencer with 300 ms yellow / 100 ms all-red, lamp aspect table, offset/phase/slew helpers all in one go. Haven't touched control.c yet (Zephyr/RTOS loop is the only unfamiliar part).
Expect: pure helpers compile; quick check passes those worked examples.
Feeling: confidence 4/5, annoyance 1/5 — devicetree/Kconfig noise not relevant yet.
Next: run the native check, then write uv_control with the startup flash, cycle and button debounce.
Result: check passed, 8 cases 0 failed. Pure functions look right.
Feeling: confidence 4/5.
Next: write control.c next block.

## Block 2 (~min 28)
Doing: wrote uv_control: 1500 ms yellow flash (50 ms toggle), 500 ms all red, absolute-scheduled six-phase cycle from the plan, 1 ms poll for button/fault ring with 30 ms debounce on closing edges, pedestrian walk/clear state machine counted against CROSS green, flashed dark-first at 50 ms, 50 ms ped red gap between requests. Build checked with native suite.
Expect: builds; twin run should show startup and cycle green.
Feeling: confidence 3/5 — fixed-cycle math is straightforward, unsure the grader's exact pedestrian timing/overlap check will agree with my 50 ms gap and 1 ms polling.
Next: run-twin.

## Block 3, run 1 (~min 56)
Doing: ran the twin on the full control loop.
Result: 18/18 points, 11/11 checks passed, seed 487788988. Startup, cycle, pedestrian, no-dark, conflict-free all green; busy 1.2%.
Feeling: confidence 5/5, satisfied — first simulation run and it passed cleanly. Zephyr/Kconfig was less painful than expected since the harness wraps the board setup.
Next: done (unless feedback needs writing).

BLOCK DONE

