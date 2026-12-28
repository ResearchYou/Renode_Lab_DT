# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md from top to bottom once. The task is level 3: finish gw_uds.c for S3 session timeout, security access 27 01/27 02 with lockout, and 2E D0 10. The rest of the levels seems already written in the starter, so I should not touch the other files.

## Block 1, change 1 (~min 5)
Doing: implemented gw_uds_tick (end 2 s lockout and 5 s S3 timeout; S3 sets session default and clears seed_valid only) and the 27 security access case (length checks first, subfunction check, lockout 37 before seed check, xorshift32 seed, key compare with gw_seedkey_compute, third wrong key 36 starts 2 s lockout). Did not do 2E yet, ran out of this block's line allowance.
Expect: build and native tests compile; security tests maybe pass, 2E tests still fail (7F 2E 11).
Source: problem.md "Level 3: sessions that end, and security access", include/gw_uds.h, include/gw_seedkey.h.
Feeling: confidence 3/5, anxiety 3/5 — worried about the order of NRC checks and whether seed is consumed on a wrong key. I read "A seed is good for one key" so I set seed_valid=false on every key attempt.
Next: run-twin to see.

## Block 1, after run 1
Result: build passes, trusted-inputs passes, host tests 245/253. Failures are uds-14, uds-16, uds-30, uds-31, uds-32... all 2E D0 10 returning 7f2e11 because I left that case as TODO. Security 27 tests seem all green (no uds failures for 27). Run stopped before the shift because host suite is red.
Feeling: confidence 4/5, relief 4/5 — the 27 ordering I worried about passed native tests. Frustration 2/5 about not having done 2E in this block (typing budget 44 lines cost 35 min of session time).
Next block: implement 2E D0 10 with the exact check order from the problem, then run again.

BLOCK DONE

## Block 2, change 1 (~min 37)
Doing: implemented 2E D0 10 following the check order in problem.md: req_len < 3 -> 13, not extended -> 7F, not unlocked -> 33, DID != D010 -> 31, req_len != 5 -> 13, else store write_offset and answer 6E D0 10.
Source: problem.md "Level 3".
Expect: host tests all 253 pass, then the shift runs and all checks should be judged.
Feeling: confidence 4/5, nervous 2/5 — host tests should be green now, curious what the shift checks say.
Next: run-twin.

## Block 2, after run 2
Result: everything green! 253/253 host cases, 15/15 checks, 26/26 points, verdict pass. The 2E change fixed native-tests and the whole 30 s shift passed on the first full simulation run: cluster period, signal packing, door routing, e2e drops, timeout, firewall, UDS session/read/security and P2 timing.
Feeling: confidence 5/5, relief 5/5. I was anxious about the NRC order and the seed being good for one key, but the host tests confirmed it. The typing budget was a bit annoying: implementing 27 in one go cost 35 minutes last block because I typed 44 lines.
Next: nothing left to code; write feedback.

BLOCK DONE