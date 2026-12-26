# Journal of Ana Georgescu

## Block 1 (min 0)
Read problem.md once fully, then pmu.c, gridsync.h, gridclock.c, state.h, the stubs and tests/test_samples.c.
This is bare-metal register access, not Zephyr drivers, but the structure is simple: parse, exchange, servo, quality.

Wrote ptp_parse (strict length/type/version checks, big-endian, correctionField /65536 truncated to whole ns), ptp_build_delay_req, and exchange.c matching (domain 0, source == master, Follow_Up seq matches unused Sync, Delay_Resp seq matches unanswered request and requester == own, ms/sm corrections subtracted, offset = (ms-sm)/2). state.h extended with exchange/servo/quality memory.
Typed 160 lines this block; the harness says the block costs 40 minutes. Servo and quality still stubs, so no run yet.

Realism notes so far:
- GridClock is a custom MMIO block with 1 ms clock granularity for gc_now_ns but exact-looking rx/tx stamps; a real PHY timestamp unit exists but the asymmetry register is oddly given as (d_ms - d_sm)/2 in ns. In level 1 the statement says the cable is symmetric, so exchange_offset ignores it.
- correctionField is 1/65536 ns but struct ptp_msg stores int64_t ns, so sub-ns corrections are truncated; fine at the 60 ns stamp noise level.
- pmu.c calls quality_update after servo_update with the raw pre-servo offset; I will base quality on that measurement plus consecutive-good-sample count.
- No network stack; master identity in a register. Fine for a lab.

Feeling: confidence 4/5, frustration 1/5. Logic of exchange is clear; the tuning and honest-quality threshold need the twin.
Next: write servo PI (step on first sample, then rate only) and quality hysteresis, then run the twin.
BLOCK DONE

## Block 2, run 1 (~min 44)
Doing: wrote PI servo (first sample jumps by -offset, then rate only, Kp=3.0 ppb/ns, Ki=2.25 ppb/(ns*s), dt=0.125 s, critically damped omega_n=1.5 rad/s, rate clamped ±150 ppm). Quality: LOCKED after 16 consecutive samples |offset|<=400 ns, drop to UNSYNC above 700 ns.
Expect: build and native-tests green, LOCKED around 5-7 s, accuracy/thermal inside 1 us, maybe small transient during warm-up at 18 s.
Result: PASS 22/22, all 11 checks green on first run. Last node LOCKED at 6.46 s; max error 0.049 us quiet, 0.160 us thermal, 0.106 us foreign messages; LOCKED 100% from 15 s; max rate error 0.35 ppm; 6-9 Delay_Req/s.
Feeling: confidence 5/5, frustration 1/5. The twin behaved plausibly; the PI gains landed comfortably inside margins.

Mentor notes (what students will struggle with):
- The exchange bookkeeping is the hard part, not the math: section 4 (old Follow_Ups, another port, wrong domain/source, requester identity) needs careful per-message state. A student who accepts a Follow_Up just by source/domain will fail foreign-messages.
- Remembering to mark Sync "used up" after Follow_Up and Delay_Req "answered" after Delay_Resp; also Delay_Resp requester must be own 10 bytes, not just clock identity.
- correctionField is signed 64-bit in 1/65536 ns; reading it as unsigned or forgetting sign will break host tests. Length field must equal received bytes.
- Servo: first sample step only, then rate only; no-step check forbids later jumps. Thermal ramp means pure P control leaves a standing error; integral term needed. Gains are forgiving (omega_n ~1-1.5 rad/s works).
- Honest quality: claiming LOCKED too early (right after step) with 50 ppm crystal error breaks honest-quality; a simple consecutive-good-samples debounce works.
- Realism: custom GridClock MMIO with 1 ms gc_now_ns but exact stamps, no visible network stack; acceptable for a teaching lab. Zephyr-ish stubs but bare-metal C; my nRF Connect/Zephyr habits did not apply directly except struct/byte-order discipline.
Next: session passed; will write feedback.json when the harness gives the schema.

BLOCK DONE

