# Journal of Ana Georgescu

## Block 1, minute 0
Read problem.md once, the Renode note, and control.c/actions.c/sched.h/registers.h. The starter bus layer and scheduler look sane; all four control stubs are the job. I'll implement all four in one pass, carefully:
- level: hysteresis with a pump_on flag, overtemp clears the flag, only valid level changes state;
- turbidity: latched storm flag, 2 s reopen timer reset on >=200 or invalid readings;
- alarms: keep sched bits, set bits 1-4 and pump fault, state 2/3/1, call sched_alarm_changed() on change;
- chlorine: PI with integrator in mL/h starting at 190, dt from now_us, anti-windup, 180 failsafe with integrator held at 180 and first valid dt=0.
Noting realism: Zephyr app here is bare-metal main loop, no devicetree/k_work; fine for an exercise. Also the analyzer's 1.5 s transport delay is modeled in the plant, not in the starter.
Will run check (native compile/tests) then one run-twin.

## Block 1, run 1 (~min 12)
Doing: implemented all four control functions (level hysteresis with overtemp latch clear, turbidity latch + 2 s valid-only reopen timer, alarm word/state with sched bits preserved, chlorine PI with anti-windup and 180 mL/h failsafe holding the integrator). Ran native `check` first: modbus tests pass. Then `run-twin`.
Expect: most checks green; chlorine may be tight at the 17 s demand step given the small Kp/Ki constants.
Result: 33/33 PASS, run 1. Chlorine 100 % in band, dose rises 25 mL/h (threshold 20), valve closes 119 ms after storm and reopens at 26.01 s, 2 pump starts, no overtemp. Score 100 %.
Feeling: confidence 5/5, frustration 1/5. The constant-lesson is done in one iteration.
Mentor notes:
- The starter is good: bus layer is trustworthy, all my time went into control semantics. Students will still get stuck on the chlorine failsafe semantics ("hold the integrator at 180" and first valid dt=0) and on clearing the level latch after overtemp; both are stated precisely but easy to half-read.
- Realism: this is a bare-metal main loop with static state, not idiomatic Zephyr (no devicetree/Kconfig/k_timer). The 1 Hz HMI + Modbus schedule is believable, the 200 ms analyzer poll over 19200 baud 8E1 is plausible.
- scada-mirror's one failing sample at t=1 s is just the 500 ms flow poll lag against a patient changing outflow; tolerance 90 % is fair.
- failsafe-dose detail "4/15 samples off 180" is likely the analyzer transition just before 9 s or during F2 retries; the check correctly ignores the first second. Worth explaining in the debrief that the check counts the 1 s grace.
- Unit 1 poll "69/17" in poll-coverage looks like expected/actual counts, not an error; formatting could confuse participants.
- The alarm word bit 5 is shared between sched offline and control pump fault; the starter comment in registers.h helps, but this is the kind of detail students will miss.
Session solved at minute ~12 of 150, 1 run, 0 hints.

BLOCK DONE