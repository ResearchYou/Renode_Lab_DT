# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, renode/README.md and the firmware files. I am Sofia; I will write the
equations before coding.

Terms I did not know and where I found them:
- CRC-16/CCITT-FALSE: problem.md section 3 gives polynomial 0x1021, start 0xFFFF, no
  reflection, no final XOR, and the test value 0x29B1 for "123456789". I still do not know
  what "reflection" means in practice; the statement says "no reflection" so I only shift left.
- RS-485: glossary: "the two-wire bus the controllers share". OK.
- ppm: glossary: parts per million. 600 ppm on a 10 s cycle is 6 ms.
- AR: glossary: all red (PH_AR_MAIN, PH_AR_CROSS).
- PLAN/PREEMPT/RELEASE belong to level 3; centre sends none here.
- "slew" is not defined; section 2 shows slew_ppm(+2) = -400, so positive error (our
  clock ahead) means slow the clock down.

Bits/bytes equation for frames:
  frame = addr(1) type(1) len(1) payload(len) crc_hi crc_lo
  total = len + 5, payload len <= 16.
For CRC I will use the bitwise shift-and-xor recurrence:
  crc = 0xFFFF; for each byte: crc ^= byte<<8; 8 times: if bit15: crc=(crc<<1)^0x1021
  else crc=(crc<<1). (source: problem.md section 3)

Ambiguities noted:
- R5 says the six phases add up to cycle_ms exactly ("no spare time"), yet the note
  under R1 says all red may be longer while waiting for the corridor grid. For now I keep
  the level 1 phase durations (yellow 300, all red 100) so the sum is main+cross+800.
- R9 says "This holds from the 14th second of the run on." I do not know for sure why 14 s;
  I guess it is the settling grace time.
- R14 "One lit and one dark part together are the period: 50..200 ms" is worded strangely:
  I read it as a full on+off period of 50..200 ms. Existing 50 ms lit + 50 ms dark = 100 ms
  fits. I keep it.

Doing: implement frame.c (CRC and frame_parse) first, because problem.md says host-tests
stop the run if frame.c is wrong.
Expect: the worked CRC 0x29B1 passes; frame_parse accepts the worked SYNC frame and rejects
bad len/CRC.
Result: `check` says "tests: 9 cases, 0 failed". Good, CRC and parser compile cleanly.
Feeling: confidence 4/5, frustration 1/5. The pure part is clear; the timing/frame loop in
control.c is the part I still need to think through carefully.
Next block: plan the control loop changes (frame reception filtering, corridor clock with
slew_ppm, holdover, fault flash and RESET restart) on paper before touching control.c.
BLOCK DONE

## Block 2, start (~min 20)
Before coding control.c I write the timing equations.

Corridor clock. Let corr_ns be my estimate of corridor time in nanoseconds, advancing once
per local millisecond:
  corr_ns += 1_000_000 + ppm.
At a SYNC received at local time t_rx with corridor time C, the predicted corridor time
was corr_at_rx = corr_ns - age*(1e6+ppm), age = now - t_rx.
  phase_err_ms = round((corr_at_rx - C*1e6)/1e6)
  ppm = slew_ppm(phase_err_ms)   (source: problem.md section 2: error +2 -> -400 ppm)
This is the software PLL. Before the first MAIN green I may set the clock at once:
  corr_ns = C*1e6 + age*1e6, ppm=0.
After that I only change ppm; no jump. During silence I keep the last ppm, so the corr clock
continues on its own (R13). I estimate drift during a few seconds of silence is at most
300 ppm * 5 s = 1.5 ms plus the ~1.5 ms PLL error, under the 5 ms limit.

Cycle schedule in corr time. Start phase boundaries accumulate exactly:
  next_corr_start = corr_start + duration_ms*1e6
instead of restarting at the detected loop instant, so the 1 ms loop rounding does not add
up over six phases. Sum = main + cross + 300 + 100 + 300 + 100 = main+cross+800; assuming
cycle_ms is that sum, a green started on the grid keeps landing on the grid.
First green: after flash 1500 ms (R1 allows 1000..2500) and all red >=300 ms (keep 500),
wait in PH_ALLRED_START until corridor_phase(corr_ms, offset[node], cycle)==0, then enter
PH_G_MAIN and lock the clock. All red may be longer while waiting (note under R1).

Frame reception: bytes are read with uv_bus_get. I assemble from the len byte; on a complete
frame call frame_parse, ignore bad CRC, then accept only addr 0x0F or 0x10+node (R8).
SYNC 0x01: payload 4 bytes big endian. RESET 0x05: 1 payload byte (group, any value), and
restart startup (R14).
Fault: any uv_fault_get edge with level 1 enters PH_FAIL_FLASH until a RESET frame.

I have 60 typed lines hard allowance this block, so I split the control.c edit in two:
this block helpers + bus/fault reception + clock state; next block the phase schedule and
flash logic.

Doing: add phase_ms helper, corr clock/SYNC parser, RESET restart and fault capture.
Expect: no run yet (transition still old local-clock code); next block finishes it.
Result: added phase_ms, the software corridor clock, SYNC phase-error/slew calculation,
address+CRC filtering, RESET restart and fault entry. `typing-left` says 58 typed lines of
60, so this block runs long (~38.7 min). I do not run-twin yet because the phase transition
still uses local now instead of corr_start and the flash formula ignores PH_FAIL_FLASH.
Feeling: confidence 3/5, frustration 2/5. The PLL sign and overflow worry me a little; diff
uses int64 nanoseconds so 240 s is 2.4e11 ns, safe.
Next: replace the transition block to use corr_start + exact phase_ms boundaries, align the
first MAIN green in PH_ALLRED_START, and include PH_FAIL_FLASH in the flash calculation.
BLOCK DONE

## Block 3, edit + run 1 (~min 59)
Doing: replaced the phase transitions. Normal phases now use corridor-clocked elapsed
  cel = (corr_ns - corr_start)/1e6,
and on seq_step I advance corr_start by phase_ms(ph)*1e6 (the exact boundary, not `now`)
so the loop latency does not add up. Startup after flash+500 ms all-red waits in
PH_ALLRED_START for corridor_phase(corr_ms, offset[node], cycle)==0, then enters MAIN green,
sets corr_start=corr_ns and clock_locked=1. Fault flash now shares the 50 ms on/off flash
formula with PH_FLASH_START. Also PH_FAIL_FLASH is skipped by seq_step. `check` compiled
clean, 9/9 host cases.
Expect: startup flash, then first MAIN green on the grid; controller cycles at the plan's
cycle; SYNC keeps it aligned; silence holds; fault flashes until RESET; RESET starts up
again. I worry about R9 cycle sum (does plan.cycle_ms equal main+cross+800?) and about the
first GREEN alignment.
Feeling: confidence 3/5, nervous about the first full twin run.
Result: the twin passed everything, 34/34 points, 17/17 checks. MAIN green off the grid by
2.40 ms (limit 5), cycle length changed by 2.00 ms (limit 6), green wave band 0.999 of MAIN
green, silence off by 2.06 ms, fault flash 1.0 ms after fault edge. My worry about
main+cross+800 was unfounded: cycle off by 1.60 ms only.
Feeling: confidence 5/5, relief 5/5, slight surprise it worked on the first run. The PLL
rounding and keeping the last ppm through silence were the parts I was least sure of.
Next: session goal reached (pass); ready to write feedback.json when the harness asks.
BLOCK DONE

