# Journal of Ana Georgescu

## Block 1, before run 1 (~min 12)
Read the whole statement once and the given files. Implemented `frame.c` (CRC-16/CCITT-FALSE,
length and CRC checks in `frame_parse`). Rewrote `control.c`: the six normal phases are driven
by a Q16 corridor clock against the offset grid (so MAIN starts on phase 0), SYNC steers the
rate through `slew_ppm` (first SYNC snaps, later ones only slew), holdover just keeps the last
rate, fault flashes both yellows until a valid RESET, then startup again, and ped phases still
fit before the grid boundary. Addr filtering accepts broadcast or 0x10+node only.
Note: `seq_step` unchanged; its phases sum ignores any slack in `cycle_ms`, but the grid mapping
puts slack in all-red, which R3 allows.
Expect: host tests pass, grid/holdover/fail-safe green; will watch slew-limit and ped timing.
Feeling: confidence 4/5, realism 4/5 (the 1 ms polling loop is a bit un-Zephyr, but the harness
clock interface forces it).
Next: run-twin.

## Block 1, after run 1 (~min 37)
Result: 27/34. Build, host, bus-filter, grid (off 1.85 ms), slew (1.20 ms), holdover,
fail-safe and pedestrian all pass. Three reds:
- startup-sequence: my if/else chain fell into the grid branch even in PH_FLASH_START, so it
  never flashed at boot (lamps log shows MAIN_G at 1.2 ms). Bug, not a realism issue.
- min-green: same bug (green at boot, and immediately after RESET at 61.146 s).
- green-wave: band starts 1.3 ms after the platoon (limit 0). The offsets have a 2 ms lead;
  my proportional slew has steady-state lag crystal_ppm/200 up to 1.5 ms and differing signs
  between boards eat that lead. I tripled the error into slew_ppm (still clamped +/-600 ppm)
  to cut the steady-state lag to ~0.5 ms.
Expect: green-wave margin restored, startup/min-green fixed; watch slew-limit with the higher
loop gain (quantisation jitter could make cycle length wobble).
Feeling: confidence 4/5, frustration 1/5. The twin's 1 ms polling loop is a little artificial,
but bus/fault/button interfaces are clean.
Next: run-twin.

## Block 1, after run 2 (~min 60)
Result: 34/34, all 17 checks green. Startup fixed, min-green shortest 2818.8 ms, green wave
narrowest band 0.999 of MAIN green, grid off 2.60 ms (limit 5), slew 1.20 ms (limit 6),
holdover 1.60 ms, fail-safe flash 0.6 ms.
Feeling: confidence 5/5, frustration 0/5. Solved in two runs and no hints.
Mentor notes: students will trip on (1) using local elapsed time instead of the grid for
phase transitions, (2) the proportional slew's steady-state lag eating the 2 ms wave lead,
(3) forgetting to exclude the startup phases from the normal phase branch (my first bug),
(4) frame reassembly/filtering. The 1 ms polling loop is the least Zephyr-like part; real
hardware would use a timer/work queue. Otherwise the twin's bus, fault and button behaviour
is realistic enough.
BLOCK DONE

