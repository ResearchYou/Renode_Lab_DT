# Journal of Ana Georgescu

## Block 1 (~min 0-20)
Read problem.md once, then the headers and starter sources. Fixed layout, sensible split: R1 in gw_e2e.c, R2/R3 in gw_cluster.c, R4 in gw_doors.c + on_body, R5 in on_body, level 1 UDS in gw_uds.c.
Implemented:
- gw_e2e_validate: DLC==8, CRC before counter, mod-16 step 1/2 accepted, repeat dropped keeping ref, jump dropped moving ref; first good frame sets ref.
- gw_cluster: 30 ms strict timeout, two consecutive good 0x101 frames for SpeedValid, invalid or timeout resets pending; invalid keeps last accepted value/SpeedValid until timeout (so bad frames do not blank 0x300). Conversions rounded with integer math; PackPower uses raw product/100000 (0.1 V * 0.1 A -> kW) halves away from zero, saturated -127..127.
- gw_doors: mask 4 bits, change flag, counter +1 then pack 0x210.
- on_body: 0x7E0 -> diag, 0x310 -> unpack/set/ immediate 0x210, everything else ignored (firewall). No echo on body.
- gw_uds: session stored/echoed, F195 -> 62 F1 95 "VG03", unknown DID -> NRC 31, S3 expiry in tick.
Realism note for mentors: the "alive counter" reference reset on timeout is handled in two places (handle_pt_frame and cluster_build), which is a bit redundant but harmless. Also, 0x210 is sent through the queue with delay 0, so a body RX callback only enqueues; should still be well inside 20 ms. Before run: expect native-tests green; watch for strict > vs >= at 30 ms and pack-power scaling.

### Result (run 1)
PASS, 23/23 points, 14/14 checks, 151/151 host cases on first try. Door change delay max 66 us (well under 20 ms), no firewall leaks, SpeedValid 0 on 23 frames during the silent gap. Session cost 34.2 min for 137 typed lines, so the "hardware" works but the typing charge is steep for a single-pass implementation.
Mentor notes: the starter is realistic and the task statement is precise enough to implement from the rules alone. The 20 ms door bound is measured from the body frame to the pt frame; queuing in forward_thread is fine. What students will struggle with: CRC byte ordering (data id MSB first) is given in vg_e2e_crc8, so mostly a trap if they write their own CRC; the alive-counter reference after a jump vs repeat; PackPower scaling (0.1 V * 0.1 A -> /100000, not /1000 as the comment shorthand suggests); and the 2-frame recovery/30 ms strict boundary. Realism: polling with irq_lock in the receive path and calling gw_cluster_tick before validation is a reasonable Zephyr pattern, though on real hardware I would use a k_timer or work item instead of three busy sleeps in main; the 2 kHz tick explains the 100 us period jitter. No hints needed, no hardware oddity observed.
BLOCK DONE