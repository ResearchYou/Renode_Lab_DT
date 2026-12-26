# Journal of Ana Georgescu

## Block 1, before run 1 (~min 20)
Read problem.md and vangate.dbc once, skimmed main/gw_*.c. Level 1 (E2E, cluster, doors, firewall, single-frame UDS) is already filled in; the TODO(level 2) markers are in gw_isotp.c (TX segmentation, FC parsing, STmin), gw_uds.c (VIN F190, drops D001) and diag_thread (multi-frame send). Implemented all three: FF + CF with SN wrap and BS/STmin, WAIT/OVFLW status handling, STmin decode (0x00..0x7F ms, 0xF1..0xF9 100 us steps, else 1 ms), VIN 20 bytes, 51-byte drops answer big-endian, and the diag_thread loop that waits for FC in diag_fc_q and sleeps STmin between CFs. Expect native-tests green; shift should pass all level 1+2 checks if timing/first-response is fine.
Feeling: focused, 2/5 uncertainty (mostly around host-test edge cases on FC state).
Next: run-twin.

## Block 1, after run 1 (~min 25)
Result: all 230 host cases pass and all 14 checks pass, score 23/23, first run. Max UDS first-response latency 340 us; 0x7E8 frame count 40 includes the multi-frame transfers. Door change delay 66 us. Seed 973114801.
Notes for mentors / realism: level 1 was pre-filled, so the "level 2" task is really only ISO-TP TX + two UDS reads, ~100 lines. Real hardware caveat: the door latency is effectively zero because RX callback enqueues directly; on a real gateway with a slower rtos task the 20 ms bound would be tighter. Also the FC queue is never flushed between requests; with a misbehaving tester a stale FC could leak into the next transfer unless the tester is strictly request/response. Otherwise the copy and sleep behaviour (ISR lock held while enqueueing) is reasonable for Zephyr with a 2 kHz tick.
Feeling: satisfied, confidence 5/5.
BLOCK DONE

