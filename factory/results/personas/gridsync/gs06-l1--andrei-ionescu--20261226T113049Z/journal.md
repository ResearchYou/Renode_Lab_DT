# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Looked at the starter code first (obviously), then skimmed problem.md. Zephyr/NOT STM32 HAL, no CubeMX, everything is plain C files the grader calls on the host too. Annoying toolchain, but the structure is clear: parse PTP big-endian frames, run the exchange state machine, then a servo and a quality flag. Typing budget is 70 lines this block so I'll do messages + exchange now, servo + quality next block.
Plan: state.h, ptp_msg.c, exchange.c.

## Block 1, run 1
Did: wrote state.h, ptp_msg.c, exchange.c all in one shot (typed 138 lines, over pace, so the block ran long). Ran the twin.
Result: build PASS, trusted-inputs PASS. Host suite 44/56. Failures shown: parse-sync got time_ns=0 (grader wants the body time filled even for Sync, although problem.md says "a time that means nothing" — annoying, they still check it), and all servo cases because servo.c is still the stub. Quality stub probably also among the unlisted failures.
Feeling: confidence 4/5, frustration 3/5 at the Zephyr/Renode setup and the hidden extra checks in the parse output.
Next: next block finish servo.c and quality.c, and fill time_ns for Sync too (and Delay_Req body ticks nothing).

## Block 2, run 2 (~min 39+20, wait after run not counted)
Did: filled time_ns for every parsed message (Sync included), wrote servo.c (first sample = step, then PI kp=4 ki=8 at 8 Hz, clamp +-200000 ppb) and quality.c (LOCKED after 8 consecutive offsets <=500 ns, unlock above 800 ns). 33 lines, on pace.
Expect: host suite 56/56, servo and quality checks green, maybe quality threshold too tight at first.
Result: 56/56 host, all 11 checks PASS, 22/22 points. Last node LOCKED at 2.30 s, largest error 0.085 us, LOCKED 100% after 15 s, largest rate error 0.50 ppm. No hints used.
Feeling: confidence 5/5, satisfaction high. Still think the Zephyr/Renode setup is clunky compared to CubeIDE + a debugger, and the hidden parse expectation for Sync's meaningless time was a gotcha, but it works first try on the servo side.

BLOCK DONE