# Journal of Cristian Neagu

## Block 1, run 1 (~min 40)
Did: wrote all three files at once. Record: gen+1, crc over first 12 bytes, write both copies A and B with same state. Fault: 3 consecutive >4.0W EPS reports -> off 2000ms; ADCS no rate report for 500ms -> off 1000ms. Planner: predictive charge at eclipse with payload off, reserve 20 points (threshold 66%), measured array power, handles eclipse_entry in orbit or bench tenths by magnitude.
Expect: build + native tests green, maybe some bench checks red.
Feeling: confident 4/5, rushing 3/5.
Next: run-twin and fix the first red check.

## Block 1, run 1 result (~min 40)
Result: build PASS, native 104/104 PASS, energy-floor PASS (51.96%), payload-yield PASS (35.7%). But after power cut 1 at 57 s the OBC stops seeing CAN reports/telecommands: HK keeps going every second with soc=0 rate=0, commands get no ACK, switches stay 03. Record state itself looked restored (mode=2, seq continues, last_counter kept). Before the cut everything was fine. All later checks (R3,R4,R5,R6,R10,R13,R14,R15) fail from that one thing.
Feeling: confused 2/5, frustration 4/5. Why does CAN RX die only after the power cut?
Next: figure out why reports/commands vanish after reset. Maybe inspect boot path or bench driver.
BLOCK DONE

## Block 2, run 2 (~min 45)
Doing: after cut the CAN controller probably stays active from before the CPU reset, so the driver's second can_start skips enabling RX. Added a guarded can_stop(can) at the start of record_load so CAN is clean before bench.c starts it again.
Expect: reports and ACKs come back after cut 1; R3/R4/R5/R10 go green, maybe R13 record still issues.
Feeling: 3/5 hopeful this is it.

## Block 2, run 2 result (~min 60)
Result: can_stop fix worked! 15/16 checks pass, R14 still fails only because no normal inrush/4.0 W transient was in the "judged" high-charge zone. My planner switched payload on too early at ~52-60% in sun, so battery never got high. Added soc >= 78% requirement before turning payload on (charge first, pictures later).
Expect: transients at high charge get judged and pass; floor/yield still fine.
Feeling: 4/5, close.
Next: run-twin.

## Block 2, run 3 result (~min 65)
Result: transients now judged, but R14 says payload switched off at 74277 right after 4.5/4.0 W reports. Cause: my new soc>=78 threshold had no hysteresis; planner turned on at 78.0%, charge dipped to 77.5% and planner switched off 32 ms after the transient. Fix: use p->on hysteresis, only require soc>=78 when turning on, stay on while pred>=66.
Expect: passes all 16.
Feeling: 5/5.

## Block 2, run 4 result (~min 68)
Result: ALL 16 checks pass, 34/34. 104/104 host tests. Planner yield 73.9%, floor 60.4%. Latch-up cleared in 5 ms, one normal 4.5 and one 4.0 transient judged and not switched off. Done.
Feeling: relieved, 5/5. The only real trap was the CAN controller needing can_stop after the CPU reset before bench.c restarts it.
BLOCK DONE