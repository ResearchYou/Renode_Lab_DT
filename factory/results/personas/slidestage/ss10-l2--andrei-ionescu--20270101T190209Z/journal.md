# Journal of Andrei Ionescu

## Block 1 (min 0-20)
Read the starter first: slidestage.c is a one-axis TIM2 interrupt thing, level 1. Problem statement only after that (source: problem/problem.md "What you get", "The requests"). The pure functions look done; the TODO list is the second axis/straight line, homing, STOP and the reference-mark fault. No HAL names here, just raw TIM2/TIM3 registers and Zephyr IRQ_CONNECT, so at least the register style is familiar.

Started rewriting slidestage.c with two axes (TIM2 x, TIM3 y), a shared axis state machine and concrete decel profiles. Wrote the structs, integer sqrt and speed_at helper. Next: timer ISR, decel start, step pulse, then move/home/slip. Feeling: confidence 4/5, annoyance 2/5 (no STM32CubeIDE, no HAL, everything through this twin thing). No run yet: file is half-written.
BLOCK DONE

## Block 2 (min 20-40)
Added the motion helpers: end_axis/step_axis with a timestamp per pulse, start_decel building a reversed trapezoid shape from the current speed (source: problem.md "The timer", "The pure functions"), line_interval for the minor axis (sums the major axis intervals between two minor steps so both axes start and end together), and homing speed helpers. No run yet, still building the bottom half. Feeling: confidence 4/5, annoyance 3/5 at raw-register Zephyr setup; the maths is straightforward.
BLOCK DONE

## Block 3 (min 40-~73)
Wrote the shared timer ISR: move steps with STOP and mark/slip detection, deceleration finishing into done/fault/home, fast homing with trigger on switch closure, back-off waiting for 5 ms open plus 20 steps, and slow approach with 1 ms debounce checks stopping on the closure step. Typed more than the pace (115 lines) and the harness charged 32.9 minutes, annoying. No run yet: ss_start/ss_move/ss_home still missing, so build would fail. Feeling: confidence 4/5, frustration 3/5 (typing budget + no IDE).
BLOCK DONE

## Block 4 (min 73-~94)
Added ss_start with TIM2/TIM3 setup and the two IRQ_CONNECT calls, pause_needed, and the homing phase start functions (fast, back-off, slow). Slightly over pace again (73 lines, 20.9 min). Still no build because ss_move/ss_home body missing. Feeling: confidence 4/5, frustration 3/5.
BLOCK DONE

## Block 5 (min 94-~116)
Wrote home_axis (initial closed check, fast negative, back-off, slow negative with pauses between reversals), ss_home, the position answer helper and setup/launch helpers for normal and line moves. 78 lines, 22.3 min. Still no build: ss_move not written yet. Feeling: confidence 4/5, frustration 4/5 at my typing pace being charged extra.
BLOCK DONE

## Block 6 (min 94-134)
Wrote ss_move: soft-limit refusal on both axes, absolute target conversion, zero-delta done, reversal pause on either moving axis, line vs single-axis setup, both enables and timer launch. Hit the 140-line allowance and had to strip the wait/answer tail into the next block; block charged 40 min. Ran check: 24/24 host cases pass. Feeling: confidence 4/5, frustration 4/5 (the harness punished typing speed like a real IDE build would not).
BLOCK DONE

## Block 7, run 1 (~min 134)
Doing: finished ss_move with the wait on both axes and fault/done answer; ready for first twin run (source: problem.md "The requests", "The checks").
Expect: build passes and most level 1 checks stay green; homing/path/stop/slip may have bugs to read in stage.log.
Result: build/host-tests/trusted pass, but home request 1 never answered; stage.log shows x fast approach and decel stopping at 0.445 s, then nothing. Found start_decel set dtotal=2*n so ST_DECEL took an extra step past the shape and scheduled garbage interval. Fixed dtotal=n.
Feeling: confidence 4/5 (stupid off-by-factor bug, but found it from the log quickly), frustration 3/5.
Next: run 2 to check homing and the rest.
## Block 7, run 2 (~min 140)
Doing: fixed decel step count.
Expect: request 1 answers, probably home/path/stop/slip issues remain.
Result: 32/37! answers, position, enable, soft-limit, pause, deadline, home, path, stop, slip, idle all pass. Only reported and no-loss fail: on request 2 the minor y axis lost 41 steps during the fault decel because speed_at() used y's stale homing shape instead of the line's major-axis speed.
Feeling: confidence 5/5, frustration 2/5 — big jump, one clear bug.
Next: fix line-minor speed for decel and run 3.
## Block 7, run 3 (~min 145)
Doing: speed_at on minor axis now scales the major axis current speed by M/L; added major pointer in setup_move_axis.
Expect: no lost y steps, 37/37.
Result: 37/37, all 17 checks pass (build, host-tests, trusted, run-completes, answers, position, reported, no-loss, enable, soft-limit, pause, deadline, home, path, stop, slip, idle). Run 3 seed 1941145660.
Feeling: confidence 5/5, satisfaction 5/5, still annoyed 3/5 about the Zephyr/Renode tooling vs Keil/CubeIDE and the typing-time accounting. Done before time.
BLOCK DONE

