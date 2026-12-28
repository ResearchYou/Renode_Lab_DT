# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter modules first (main.c, pg_codec.c, supervision.c, scan.c, stroke.c, inputs.c). This looks like a standard black-channel safety protocol: CRC-32 over conn id + PDU, sequence supervision, watchdog, passivation. I know CAN/CANopen style safety frames from work, though Zephyr is new. Read the problem statement quickly to confirm the PDU layouts and connection ids.

## Block 1, before check (~min 12)
Doing: filled in TODO 1 in pg_codec.c (reflected CRC-32, conn id as 4 LE bytes, INPUT/OUTPUT/XSTATE pack and check, classify) and TODO 2 in supervision.c (sync/sequence, CRC/sequence errors, 30 ms timeout, passivation, reset edge after 2 valid telegrams).
Expect: sample suite mostly green.
Result: sample suite 24/24 PASS on first try. Compiler clean with -Werror.
Feeling: confidence 4/5, frustration 1/5. The protocol is straightforward, nothing surprising except I typed more lines than the block pace.
Next: run the full twin to see the 17 checks (segments P, N, E).

## Block 1, after full run (~min 37)
Result: full twin run PASS, 17/17 checks, 100/100 points on the first run (PG_SEED=393939843). Host suite 167/167. Boot to IDLE at 0.100 s, 7 strokes in P, curtain share 7.0 ms per channel, all F1-F8 classes and bounds right, E1-E3/D1/D2 right, V1 LOCKOUT +40 ms, X1 +29 ms, XL1-XL6 all ignored.
Feeling: confidence 5/5, frustration 1/5. Honestly smoother than work: on STM32 I would have spent a day on a bootloader and HAL headers to get a black-channel test rig like this. Zephyr was completely hidden by main.c; I barely wrote any Zephyr code, so the CV item is thin, but the protocol and safety logic were clean.
Next: done. BLOCK DONE