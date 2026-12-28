# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and gw_uds.c. Level 3 adds three things: S3/lockout in tick, 27 security access, 2E write.

Equations/state notes from problem.md:
- S3: if extended and (now - last_request) > 5 000 000 us -> session=default, seed forgotten. At exactly 5 000 000 us it is still extended. Timeout does NOT clear unlocked or wrong-key count.
- Lockout: active for 2 000 000 us. At expiry attempts=0 (after lockout count starts from 0). Right key sets attempts=0.
- xorshift32: s ^= s<<13; s ^= s>>17; s ^= s<<5; one step per 27 01 from uds->rng (init 0x9E3779B9 if run_seed 0), answer 67 01 + s big-endian.
- 27 order: length (len<2, or 01 len!=2, or 02 len!=6) -> 13 even in lockout; bad subfn -> 12; lockout -> 37; then 01 seed / 02 checks seed_valid (no seed -> 22), consumes seed, key big-endian; right -> 67 02 unlocked attempts=0; wrong -> 35, 3rd wrong -> 36 + 2 s lockout.
- 2E order: len<3 ->13; not extended ->7F; not unlocked ->33; DID!=D010 ->31; len!=5 ->13; else store 16-bit offset big-endian (not stated explicitly in problem.md, assuming UDS big-endian) and answer 6E D0 10.

Doing: implement tick and the 27/2E cases in gw_uds.c. Keeping style compact with a local NRC macro to stay near the typing pace.
Expect: native-tests for level 3 go green.

## Block 1, run 1 (~min 36)
Result: every check passed on the first run: 253/253 host cases and 15/15 lab checks, score 26/26 (seed 1467511474).
Feeling: confidence 5/5, relief 4/5. I was careful with the negative-answer order and the S3 boundary (> not >=), and it worked. The only wording I had to guess was the byte order of the two offset bytes in 2E D0 10; I assumed big-endian like the other UDS values and the test accepted it. Also problem.md says the S3 timeout forgets the seed but keeps unlocked and wrong-key count; I followed that literally.
Next: session passed, write feedback if asked.
BLOCK DONE

