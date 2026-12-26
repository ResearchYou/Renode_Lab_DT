# Journal of Ana Georgescu

## Block 1 (~min 20)
Read problem.md once, then pmu.c, gridsync.h, the stub files and the renode note.
Notes for mentors: the exchange is a textbook PTP two-step E2E exchange. The
correctionField is in 1/65536 ns (signed 64-bit big-endian), and the offset
formula is (ms - sm)/2 - asymmetry; gave myself two unit tests in my head from
the sample test (offset +500) and checked the arithmetic twice. The "foreign
messages" section is mostly a filtering/state-machine problem: check domain,
source in all 10 bytes, sequence id, requester in all 10 bytes, and mark the
Sync as used up once its Follow_Up is accepted. A new Sync restarts the exchange.
Hardware note: gc_now_ns() steps ~1 ms; can't timestamp in software, must use
the frame rx/tx stamps. That is not how an STM32 normally works (you'd use a
timer capture), but it is a reasonable emulator simplification. SysTick error
also means don't use timers for interval; 8 exchanges/s from the master is the
clock. Wrote ptp_msg.c (strict parse/build) and exchange.c (exchange state
machine). Still TODO next block: servo.c and quality.c. Typed 135 lines this
block, over the 80 pace; stop here and finish in block 2.
Feeling: confidence 4/5, frustration 1/5.
BLOCK DONE

## Block 2, run 1 (~min 54)
Doing: wrote servo.c and quality.c. Servo: first offset steps by -offset; after that
PI on the integrator, u = integ - Kp*e with Kp=4 (1/s), integral updated by -e per
sample (Ki*dt=8*0.125=1), clamped to +-200000 ppb. Quality: require 4 consecutive
|offset| <= 600 ns before LOCKED; drop LOCKED if |offset| > 700 ns. No hints used.
Expect: build and native tests pass; first LOCKED in a few seconds; offset stays
well below 1 us through thermal ramp; foreign-message filter ignores decoys.
Result: all 11 checks pass, 22/22 points. First LOCKED 1.86 s; worst error 0.060 us
quiet, 0.101 us thermal, 0.068 us foreign; LOCKED 100% after 15 s; max rate error
0.83 ppm; 6-8 Delay_Req/s. 56/56 host cases right. No retries needed.
Feeling: confidence 5/5, frustration 1/5 (none).
Mentor notes / realism:
- Level 1 is well posed and the decoy stretches are the right difficulty: students
  will fail there if they only match sequence ids or don't compare all 10 bytes of
  requester/source. Domain check is easy to forget.
- The emulated clock moves in ~1 ms steps and SysTick has its own error; that is
  unrealistic for an STM32 (normally a timer capture or PTP hardware timestamp),
  but it forces the correct design of using frame arrival/departure stamps. Worth
  telling students explicitly before they waste time on gc_now_ns().
- The servo is very forgiving: plain integer PI with Kp=4, integral memory, no
  output filtering or anti-windup beyond clamps, settles in <2 s with margin.
  The thermal 2 ppm ramp is small compared to the 50 ppm initial crystal error;
  students who only use a proportional term may still pass thermal if Kp is high,
  so the gain hint may be less critical than intended. Could make the ramp larger
  to force integral action.
- quality.c threshold choice was mine (600 ns enter / 700 ns drop, 4 samples). The
  test accepted it; the spec's "reason to believe < 1 us" is inherently tolerant.
- Host tests (56 cases) are fair and fast; they caught nothing for me, but they
  cover parse validation and bad messages well.
BLOCK DONE

