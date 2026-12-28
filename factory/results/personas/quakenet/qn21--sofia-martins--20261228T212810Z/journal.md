# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, quakenet.h, main.c, quakenet.c and test_quakenet.c carefully.
Terms I had to look up in the glossary: PICK, TDMA, superframe, beacon, ACK bitmap,
heartbeat, noise RMS, STA/LTA, group delay, holdover, biquad, deviation RMS, CRC-16/CCITT-FALSE,
flat line, ppm, F1..F6. Some abbreviations in the faults table are still not expanded (F9, F10
are not in the F1..F6 glossary row, but the table explains them). "QnAccel" and "NVIC" are
explained by the register table.

Equations I will need:
- Z sample timestamp: t_k = accel_start_us + (k + 1) * 10 ms, k = 0,1,...
- Health: mean = sum/N, variance = sum2/N - mean^2, RMS = sqrt(variance), healthy iff RMS >= 0.05 mg.
- Sync: net = local + offset(local); offset linear in local, slope drift/1e9; least squares
  over last 8 beacons.
- STA/LTA: STA = mean of last 50 band-passed squares, LTA = mean of last 1000; ratio >= 4.0
  for 51 consecutive samples confirms; pick_n = pending_n - 25.

Plan for this block: TODO 1 (accel_isr) and TODO 5 (qn_health_step), the shortest ones, then
run `check` to compile and run the host tests.

## Block 1, check 1 (~min 25)
Doing: implemented TODO 1 in accel_isr (drain FIFO while COUNT > 0, read X/Y, read Z which
pops, timestamp with sample_index grid, push into ring if not full, give sample_sem) and
TODO 5 in qn_health_step (500-sample sliding window with sum and sum2, deviation RMS,
ok = rms >= 0.05 mg).
Result: compile clean with -Wall -Wextra -Werror; 43 checks, 13 failed. All the health tests
passed (no FAIL lines naming rms/health). Failing are detector, sync holdover, retransmission,
which are still stubs. TODO 1 is not covered by native tests.
Feeling: confidence 3/5, frustration 2/5. Writing C pointers/bit operations is slow for me;
I had to check the ring modulo logic twice.
Note: `check` said 38 typed lines, already over the 30-line pace, so this block costs 25.3
minutes. Stop here so the block is not over the 60-line allowance.
Next: TODO 2 network-clock sync (least squares over last 8 beacons).
BLOCK DONE

## Block 2 (~min 25)
Doing: TODO 2. For each beacon I store (local, net-local) in an 8-entry ring, fit offset
against local time by least squares with x relative to the newest beacon (to avoid losing
precision on large local times), store offset at anchor and slope*1e9 as drift_ppm_x1000.
net_now = local + offset + drift*(local-anchor)/1e9, which also holds over the 8 s gap.
Expect: sync and holdover tests pass (1 s at 180 ppm, 8 s at 400 ppm).
Feeling: confidence 3/5. The regression math is familiar from my signals course, but the
units (drift_ppm_x1000) took me a while to be sure about.
Next: run `check`.

## Block 2, check 2 (~min 47)
Result: compile clean; 43 checks, 11 failed. Both sync/holdover tests passed now. Remaining
failures are detector (7) and retransmission (4), both still stubs.
Feeling: confidence 4/5, happy the maths worked first time.
Next: TODO 3 detector (the long one, STA/LTA).
BLOCK DONE

## Block 3 (~min 47)
Doing: TODO 3 detector. Energy e = z^2; sliding sums over 50 and 1000 samples; ratio =
(sta_sum/50)/(lta_sum/1000). Only compare once n >= 1000 and lta_mean > 1e-4. Pending on
first ratio >= 4.0 with pending_n = n-1; confirm when n-1-pending_n >= 50; pick_n = pending_n
- 25; re-arm when ratio < 1.5.
Expect: detector, confirmation count, rearm and flat-line tests pass.
Feeling: confidence 3/5, the off-by-one of n and n-1 is easy to get wrong, checked twice
against the example in problem.md (index 1500 -> confirm 1550 -> pick 1475).
Next: run `check`.

## Block 3, check 3 (~min 78)
Result: compile clean; 43 checks, 5 failed. All detector tests passed first try, including the
50 vs 51 confirmation count and flat-line. Only retransmission (4 tests) and serve_slot remain.
Feeling: confidence 4/5, relieved; this block took 31.3 minutes of session time.
Next: TODO 6 retransmission state and serve_slot.
BLOCK DONE

## Block 4 (~min 79)
Doing: TODO 6 retransmission state first (qn_retx_on_ack, qn_retx_on_sent), because
serve_slot is long and I want to keep under the typing allowance.
Rule I wrote down: pending frame has pending_sf; a beacon of sf <= pending_sf says nothing;
bit set -> done; bit 0 -> if retries < 3 then retries++ and send_now; else give up.
on_sent first send: pending, retries=0, seq saved. Retransmit: clears send_now, updates sf.
Expect: 4 retransmission tests pass, serve_slot still stub.
Next: check.

## Block 4, check 4 (~min 99)
Result: compile clean; 43 checks, 0 failed, ALL PASS. Retransmission tests passed.
Feeling: confidence 4/5. The host suite is green but serve_slot is still empty so a twin run
would show no frames yet.
Next: serve_slot (slot wake-up, PICK first then HEARTBEAT, retransmission via send_now).
BLOCK DONE

## Block 5 (~min 99)
Doing: TODO 6 serve_slot. Compute slot_start = sf*200ms + id*20ms, sleep_until
slot_start + 2ms, check time is still inside the slot before the 5.4ms latest start, send
retransmission if retx.send_now else queued PICK if any, then independently if sf%10==0
build HEARTBEAT: net_now(), status bits, rms_mg*1000 clamped to u16, seq=sf/10 low 8 bits.
Expect: native tests still all pass; then run the twin to see network checks.
Note: I used net_now() twice (once for slot check, once inside HEARTBEAT) because the
HEARTBEAT asks for the predicted network time the first byte leaves the radio.
Next: check.

## Block 5, check 5 (~min 126)
Result: compile clean; 43 checks, 0 failed, ALL PASS. Everything is implemented now.
Feeling: confidence 3/5, nervous about the twin because the native tests do not test
accel_isr or serve_slot timing.
Next: first network run with run-twin.
BLOCK DONE

## Block 6, run 1 (~min 126)
Doing: nothing changed; first twin run of the complete firmware.
Expect: build and native-tests pass; heartbeat-rate, sync-accuracy, tdma-discipline and
sensor-health pass or mostly pass; picks depend on the detector against real noise/faults.
Feeling: confidence 3/5, curiosity and some anxiety about the timing checks.

## Block 6, run 1 result (~min 146)
Result: all 12 everyday checks PASS, score 21/21, verdict pass. Heartbeat 22 per station;
sync max error 343 us including beacon gap; first byte 2320..3421 us into slots; picks
within -67.6..+60.8 ms; dead sensor S1 reported; retransmissions worked for S3,S4,S5,S6.
station-audit is NOT RUN (only QN_AUDIT=1); the bench traces passed (traces=8 picks=6).
Feeling: confidence 5/5, very happy and a bit surprised it passed first try. The wording in
problem.md was mostly clear; the terms I had to look up were all in the glossary, and the
example for the detector confirmation count was especially helpful.
Note: no feedback.json schema was shown by the harness in this session, so I did not create
feedback.json; if the harness asks, I will fill it in.
Next: session passed; done.
BLOCK DONE

