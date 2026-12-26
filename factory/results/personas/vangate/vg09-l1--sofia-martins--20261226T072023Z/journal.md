# Journal of Sofia Martins

## Block 1, start (min 0)
Read problem.md, vangate.dbc, vangate_dbc.h, gw_e2e.c/h, gw_cluster.c/h, gw_doors.c/h,
gw_uds.c, main.c, vg_codec.c, vg_can.c.

Abbreviations I had to guess or that are not defined in the problem statement:
- DLC (used in rule 1, "wrong DLC"): I understand it as the data length code of the CAN frame
  (frame->dlc), 8 for every message per the catalogue. The statement never spells it out.
- E2E: end-to-end protection, apparently the alive counter + CRC pair. Not defined by the text.
- CRC-8 / SAE J1850: not defined, but vg_codec.c gives vg_e2e_crc8(data_id, data), so I use it.
- ISO 15765-2, UDS, NRC, DID, P2: only explained by the response examples. 0x7F... looks like a
  negative response with a code; I read the level-1 rules literally.

Math written down before coding:
- Alive counter: d = (counter - ref) mod 16 = (counter - ref) & 0x0F.
  Accept d in {1,2} -> ref = counter. d = 0 -> drop, ref unchanged.
  d in {3..15} -> drop, ref = counter. First good frame -> ref = counter, no compare.
  Important: first frame also has to pass DLC and CRC checks; if it fails, ref_valid stays false.
- DispSpeed: raw = (veh_x100 + 5) / 10 (0.01 -> 0.1 km/h), min(raw, 4095).
- SoC: raw = (soc_x2 + 1) / 2 (0.5 -> 1 %), min(raw, 127).
- BattLow: soc_x2 < 20 strictly (9.5 % -> soc_x2=19 -> 1; 10.0 % -> 20 -> 0).
- PackPower: physical P[kW] = (packv_x10/10 V)*(packi_x10/10 A)/1000 = packv*packi / 100000.
  Halves away from zero, saturate -127..127 as int8_t.
  Note: problem.md says "/ 1000", hint 3 says "units 0.01 kW" — I will check with host tests.

Doing: implementing gw_e2e.c first (rule 1) and the four rounding functions in gw_cluster.c.
Expect: e2e-* host tests green; cluster conversion tests green.

## Block 1, run 1 (~min 31)
Result: build PASS. Host tests 115/151 PASS: all 48 e2e cases, all speed/soc/batt-low/power
cases PASS. The remaining failures are the parts not written yet (gw_cluster_tick/on_101/
on_101_invalid/build, gw_doors, uds). Note power-* all PASS with my /100000 formula, so the
hint's "units 0.01 kW" wording was misleading; the physical formula was right.
Feeling: confidence 3/5, frustration 1/5. Good start; the host log is very clear about what is
missing. The undefined abbreviations cost me some rereading but the header comments helped.
Next: implement gw_cluster timeout/recovery/build (rule 2/3), gw_doors (rule 4), on_body
(rules 4/5) and the two UDS services (level 1).

## Block 2, run 2 (~min 68)
Doing: implemented gw_cluster_tick (strictly >30 ms timeout, clears speed_valid and pending
count), gw_cluster_on_101 (two consecutive good frames before valid), on_101_invalid (clear
pending count), and gw_cluster_build (all fields, plus a static side table to remember if
0x1A0/0x130 was ever accepted, because I could not touch the header).
Result: 122/151 host cases pass. All timeout/recovery cases 11-30 now pass. Still failing:
cluster-02 (before any frame), cluster-05 (after one good frame), cluster-08 (after two good
frames), plus doors/uds not written yet.
Feeling: confidence 2/5, frustration 3/5. In 02/05/08 all my fields are 0, but the rule
"before any accepted 0x1A0/0x130, those values are 0" is ambiguous: I made BattLow 0 before
any 0x1A0, but if it is computed from the zero-initialised soc_x2 = 0 then 0 < 20 gives
BattLow = 1. I will try computing BattLow from soc_x2 directly next block and see if those
three turn green.
Next: fix that interpretation, implement gw_doors, on_body, and the level-1 UDS responses.

## Block 3, run 3 (~min 92)
Doing: changed gw_cluster_build to compute SoC/BattLow/PackPower/BrakeWarn from the
zero-initialised fields (so BattLow=1 before any 0x1A0, since soc_x2=0 < 20; that was what the
host tests wanted, contrary to my first reading of "those values are 0"). Implemented
gw_doors_set/next_frame (mask 0x0F, change detection, counter+1 mod 16, pack 0x210), on_body
(only 0x7E0 and 0x310, unpack 0x310, send 0x210 immediately on change), and UDS 10 03 ->
50 03 with session stored, 22 F1 95 -> 62 F1 95 "VG03", unknown DID -> 7F 22 31.
Result: ALL PASS. 151/151 host tests, 23/23 points, 14/14 checks. No hints were needed.
Feeling: confidence 5/5, frustration 1/5, relief. The rules were implementable once the few
wordings were resolved by the host test.
Next: session passed; write feedback.

BLOCK DONE

