# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and listed the abbreviations: BARO_SEQ, BARO_P, FAILSAFE_LAND, RMS, CRC? (no CRC here). Some names are only explained in the table of registers and in the words table. I understand the two barometer faults: stuck value while sequence counts (fault after 4 more equal values), missing sequence (>0.50 s). The slow barometer (0.46 s pauses, value repeated four times = 3 repeats) is not a fault. I noted in my notes:
- same_count counts repeats after first value: fault at 4 repeats.
- missing timer: if no new seq for >0.50 s.
- descent_vz: choose -0.55 when far from platform, -0.35 near (z <= 0.8 m), so real speed overshoot 0.1 keeps sink <=0.65 and touchdown <=0.45 m/s, and 2 m at 52 s arrives before 60 s.
- touchdown: only when in_failsafe and z_est <= -0.015, latch touchdown and disarm.
Wrote health.c. Next: run the host `check` to see compiler errors and sample tests.

## Block 1, after check (~min 22)
Doing: ran `check` on the new health.c (source: problem.md "The host suite").
Result: compiled with -Wall -Wextra -Werror, 15 pass, 0 fail. My stuck/missing/touchdown logic passes the sample tests.
Feeling: confidence 3/5, frustration 1/5. Happy the sample suite is green, but I have not seen the real flights yet, and I am not sure the descent speed -0.55/-0.35 will satisfy the landing and touchdown speed checks with the plant overshoot.
Next: run the twin to see the 16 flight checks.
BLOCK DONE

## Block 2, before run (~min 22)
Doing: running the twin on unchanged health.c to see the full flight report.
Expect: sample tests stay green; I am not sure about failsafe-landing and baro-fault timing.
Feeling: confidence 3/5, frustration 1/5, a bit nervous about the real physics.
Result: all 16 checks passed, 30/30 points! Stuck fault detected in 0.089 s (limit 0.14 s), missing fault at 0.500 s after last sample (limit 0.39 to 0.67 s). Landed at 51.1 s and 54.2 s, touchdown speed 0.35 m/s, no bounce. The -0.55 / -0.35 descent command worked as I calculated.
Feeling: confidence 5/5, frustration 1/5. Relieved that the first run passed. I noticed the report uses "windup" and "total variation" without explaining them in the statement, but the words table had windup. Undefined abbreviations: none critical, though BARO_SEQ/BARO_P only appear in register table, not in a glossary.
Next: write feedback.json if the harness asks for it.
BLOCK DONE

