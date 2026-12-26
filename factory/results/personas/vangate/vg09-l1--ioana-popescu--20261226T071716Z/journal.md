# Journal of Ioana Popescu

## Block 1 (~min 0-35)
Read problem.md top to bottom and the starter files. It is a lot at once, of.
Doing: implemented gw_e2e_validate (DLC, CRC via vg_e2e_crc8, counter step 0..2 rules) and the
0x101 timeout/recovery functions in gw_cluster.c (source: problem.md rules 1 and 3, gw_e2e.c comments).
Expect: not runnable yet, cluster build/packing functions still TODO.
Feeling: confidence 2/5, frustration 2/5. The 4-bit counter modulo arithmetic was fine from discrete math
but I had to reread the "after a jump reference moves" sentence twice.
Next: finish rounding helpers and gw_cluster_build, then doors/main/UDS and run native tests.
BLOCK DONE

## Block 2 (~min 35-76)
Doing: finished gw_cluster rounding/packing and build, added has_1a0 flag for BattLow before first BMS
frame (source: problem.md rule 2 "before any accepted 0x1A0/0x130 those values are 0"); implemented
gw_doors set/next_frame, on_body 0x310 handling, UDS 10 session echo, 22 F195 VG03, unknown DID NRC 0x31
(source: problem.md diagnostic section).
Expect: build and native-tests should mostly pass now; maybe some field or recovery detail still wrong.
Next: run-twin for the first time.

## Block 2 run 1 (~min 74)
Result: build PASS, trusted-inputs PASS, but native-tests FAIL: 148/151. cluster-02/05/08
(cluster_build before any frame, after one good frame, after two good frames) wrong, even though
the printed values look like what I expected. Took hint 4 (timeout/recovery) and my tick/on_101
logic matches it. I suspect my addition to gw_cluster.h changed struct layout/size; headers were
supposed to stay as they are.
Feeling: confidence 2/5, frustration 3/5. Of, 3 tiny failures and I can't see what's different.
Next: put the has_1a0 flag into an existing field instead of changing the header.

## Block 3 (~min 74)
Doing: removed my temporary has_1a0 handling (I had also reverted my header edit). Realized the three
failing cases were all "before any 1A0": the test expects BattLow = 1 when the unrounded SoC is 0 %
(0 < 10.0), per the literal BattLow rule, not forced to 0 at startup.
Result: run 3 PASSED everything! 151/151 host cases, 14/14 checks, 23/23 points.
Feeling: confidence 5/5, relief 5/5. Of, the bug was my own "smart" extra flag, not the actual protocol logic.
The bit packing and timeout recovery were fine after all.
Next: session done, write feedback.json.
BLOCK DONE

