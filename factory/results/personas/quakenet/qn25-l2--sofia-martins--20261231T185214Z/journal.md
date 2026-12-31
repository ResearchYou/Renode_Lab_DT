# Journal of Sofia Martins

## Block 1, start (~min 0)
Read `problem/problem.md` and `problem/level1/problem.md`, then `firmware/include/quakenet.h`,
`quakenet2.h`, `src/main.c`, `src/quakenet.c`, `tests/test_level2.c`.

Equations / notes before coding:
- Parser: a beacon is 14 bytes: `0x7E | len=10 | type=0x01 | src=0 | seq | 7 payload | crc16`.
  Keep the last 14 bytes with their local timestamps; on every byte check the 14-byte window,
  first byte 0x7E, len=10, type beacon, src 0, CRC over bytes 1..11, then report. That way junk
  before or overlapping cannot hide a real beacon, and a payload 0x7E is harmless.
- Detector: ratio >= 4.0 must hold 140 samples on the bench (`replay.py`: confirmation 140).
  First crossing index `pending_n`; confirm when `(n-1) - pending_n >= 139` (140 samples
  including the crossing). Pick = `pending_n - 25`. Check: burst <=0.5 s gives fewer than 140
  high ratios? (I will verify with the host tests.)
- Peak: store recent |z_bp| (mg); peak in samples pick_n..pick_n+99, return round(max*10)
  in 0.1 mg.
- Pd: acceleration in um/s2 is `z_mg * 9806.65` (1 mg = 9806.65 um/s2). Two 2nd-order
  high-passes at 0.8 Hz (the statement allows two or three, corner 0.8..1.0 Hz), then two
  integrations `v += a*0.01; x += v*0.01`. Keep last 512 displacements; Pd = max |x[i]| for
  i=pick_n..pick_n+299.
- AMP: payload 6 bytes: pick_t/100 (same u32 as PICK) + Pd u16 (um), sent once in own slot
  after the 300 samples from pick are in and the 3 s are over, before 5 s after arrival.

Undefined / ambiguous wording I noticed:
- "A beacon of another sender or length": I assume only type BEACON, src 0, payload exactly 7
  (frame 14 bytes).
- "confirmation of 140 samples": I take it as 140 consecutive samples >= 4.0 including the
  first crossing, not 141. The pick sample is the same either way, only a borderline trace
  could differ.
- "not before the 3 s are over": I will wait until sample pick_n+300 has arrived (3.00 s),
  not at pick_n+299.
- `QN_PICK_LEN`, `QN_BEACON_LEN` defined as 6 and 7 (payload lengths), a bit confusing.

## Block 1, check 1 (~min 20)
Implemented `qn_rx_feed` (last-14-byte window), `qn_pick_peak` (z history ring), `qn_pd_*`
(two 0.8 Hz high-passes + double integration, 512-sample history), and changed detector
confirmation to 140 samples including the crossing. Ran `check`.
Result: 135 checks, 2 failed: `behind nothing` reported 0 bytes. I forgot that on the 14th
byte `r->n` is still 13 before the update, so I returned before checking the window.
Feeling: confidence 2/5, slight frustration at my own off-by-one.
Next: fix the byte count check and run `check` again.

## Block 1, check 2 (~min 25)
Fixed: only return early for `r->n < 13`, then set `r->n = 14`. Ran `check`.
Result: 135 checks, 0 failed, ALL PASS (parser, bursts, arrivals, 1.86 s hold, peak, Pd).
Feeling: confidence 4/5, relieved; Pd passed the 5 host cases with two 0.8 Hz high-passes
and 1.5 factor checks, noise cases included.
Next: integrate parser, peak in PICK, `qn_pd_step` and the AMP frame into `main.c`.
Pace note: 54 typed lines this block, about 36 minutes of session time.

BLOCK DONE

## Block 2, before run 1 (~min 40)
Wired level 2 into `main.c`: `rx_byte` uses `qn_rx_feed`/`on_beacon`, `process_sample`
calls `qn_pd_step` on every sample, PICK field 2 gets `qn_pick_peak`, and when sample
`pick_n+300` has arrived it queues AMP with `pick_t/100` and `qn_pd_um` (only if
`health.ok`). `serve_slot` sends AMP once after PICK and before HEARTBEAT.
Expect: build passes, native tests pass, network checks show PICK, AMP and parser fixes.
Feeling: confidence 3/5, a bit nervous about AMP timing and `health.ok` for the dead station.

## Block 2, after run 1 (~min 55)
Ran `run-twin` (45 virtual s, seed 2091167713).
Result: every check passed, 28/28 points. Native suite 95/95; detector bench traces=8 picks=6;
HEARTBEATs/time/slots/PICK/no-false-pick/retransmit/beacon-resync/peak all passed.
Pd: S1=247/182um, S2=444/332um, S3=153/175um, S4=89/81um, S5=136/121um, all sent
+3.04 to +3.23 s after arrival. `station-audit` was not run (audit run only), but the run
verdict is pass.
Feeling: confidence 5/5, happy and a little surprised it worked on the first network run.
The wording I had to interpret literally (140 samples, waiting until pick_n+300) seems right.
Next: session goal reached; write feedback if asked.

BLOCK DONE

