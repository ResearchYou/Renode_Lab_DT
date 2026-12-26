# cg14: numbers with a unit in student comments

Every number with a unit in a comment of a student file at either level, with the line of
the statement that gives the same quantity.  Student files are `firmware/` (level 1; the
same files are in `given/` where they are given files) and `levels/2/firmware/` (level 2).
`#define` lines whose unit is in the macro name but not repeated in the adjacent comment
are included for completeness and marked so.

| file:line | number in the comment | statement line and the same quantity | equal? | action |
|---|---|---|---|---|
| `firmware/include/gateway.h:4` (and `given/`, `levels/2/firmware/include/`) | port 502, 10.0.0.2 (comment: listens on 10.0.0.2 port 502) | `ide/problem/problem.md:4` `10.0.0.2:502`, `:154` "on port 502"; `levels/2/problem/problem.md:141` "on port 502" | yes | none |
| `firmware/include/gw_bus.h:1` (and `given/`, `levels/2/firmware/include/`) | 19200 8E1 line | `ide/problem/problem.md:54` "the 19200 8E1 line"; `levels/2/problem/problem.md:40` "the RS-485 bus" (line speed same `gw_bus.h`) | yes | none |
| `firmware/include/gw_bus.h:14-15` (and copies) | microseconds, modulo 2^32 | no statement line gives the clock wrap (statement `:164` uses us as the log unit) | n/a | none |
| `firmware/src/main.c:1` (and `given/src/`, `levels/2/firmware/src/`) | 10.0.0.2/24 | `ide/problem/problem.md:24` "10.0.0.2/24" | yes | none |
| `firmware/src/mbap.c:5` | at least 6 bytes | `ide/problem/problem.md:158` "whole ADU length (6 + length)"; header bytes 0-5 in `:30-38` | yes | none |
| `firmware/src/mbap.c:6` | length 0, 1 or above 254 | `ide/problem/problem.md:158` same range | yes | none |
| `firmware/src/mbap.c:7` | whole ADU (6 + length) | `ide/problem/problem.md:158` same (6 + length) | yes | none |
| `firmware/src/mbap.c:18` | length n + 1 (big-endian) | `ide/problem/problem.md:158` "the length to the PDU length plus one" | yes | none |
| `firmware/src/rtu.c:25` | 1.75 ms (T3.5 gap starts a new frame) | `ide/problem/problem.md:54` "T3.5 = 1.75 ms", `:165` "T3.5 is 1750 us" | yes | none |
| `firmware/src/rtu.c:33` | 1.75 ms (T3.5 silence ends a frame) | `ide/problem/problem.md:54` "a pause of 1.75 ms or more"; `:165` | yes | none |
| `firmware/tests/test_samples.c:63` (and `levels/2/firmware/tests/`) | 500 us apart | `ide/problem/problem.md:54` / `levels/2/problem/problem.md:40` "pauses of 300 to 600 us" | yes (500 is inside 300 to 600) | none |
| `firmware/tests/test_samples.c:63` (and `levels/2/firmware/tests/`) | done 2.5 ms after its last byte | `ide/problem/problem.md:54` / `levels/2/problem/problem.md:40`: T3.5 threshold is 1.75 ms; 2.5 ms is the test's observation time, past 1.75 ms | yes (observation >= threshold) | none |
| `levels/2/firmware/src/gateway.c:2` | 200 ms (reply awaited) | `levels/2/problem/problem.md:64` "response timeout 300 ms", `:111` "times out at 300 ms"; check limit `trusted/tools/cg_checks.py:375` `198000 <= delta <= 502000` us; reference `reference/level2/src/gateway.c:18` `TIMEOUT_MS 300` | **no** | repaired comment to 300 ms; `TIMEOUT_MS` in the starter left 200 (constant, not comment; `reference/level1/src/gateway.c:2` had the same wrong comment and was also changed comment-only) |
| `levels/2/firmware/src/gateway.c:17` | 2500 us (`SILENCE_US`; unit in macro, comment "rest of the bus before a request") | `levels/2/problem/problem.md:64` "silence before a request 2.5 ms" | yes | none |
| `levels/2/firmware/src/gateway.c:81-82` | queue size 4 or 16 | `levels/2/problem/problem.md:10` "size 4 or 16", `:64` "queue size 4 or 16" | yes | none |
| `levels/2/firmware/src/gateway.c:105` | length 0, 1 or above 254 | `levels/2/problem/problem.md:63` R22 same range | yes | none |
| `levels/2/firmware/src/gateway.c:107` | reserved units 248 to 255 | `levels/2/problem/problem.md:62` R21 "248 to 255" | yes | none |
| `levels/2/firmware/src/gateway.c:110` | at least 100 ms (bus rest after broadcast) | `levels/2/problem/problem.md:61` R20 "next request at least 100 ms later" | yes | none |
| `levels/2/firmware/src/rtu.c:5` | 1750 us (`T35_US`; unit in macro, comment "silence that ends a frame on a fast line") | `levels/2/problem/problem.md:40` "T3.5 is 1.75 ms" | yes | none |
| `levels/2/firmware/src/gateway.c` / `rtu.c` duplicated comments from level 1 | as rows above (no MBAP TODO comments in the level 2 mbap.c) | same statement lines | yes | none |

Student comment rows: 19 (counting duplicated `test_samples.c` rows once per number), unequal: **1**
(`levels/2/firmware/src/gateway.c:2`, 200 ms vs the statement's 300 ms).

Review (cg15): the comment was true of the code beside it (`#define TIMEOUT_MS 200`), so changing the
comment alone left a comment that contradicts its constant.  The side that was wrong is the constant:
the statement's reference value is 300 ms and the level 1 reference sat on the lower edge of the 200
to 500 ms rule.  `reference/level1/src/gateway.c` and the level 2 starter (the same file with TODO
notes) now have `TIMEOUT_MS 300` and the comment `awaited for 300 ms`; `accepted/poll_200` keeps the
200 ms solution and stays the base of the level 1 mutants, so no patch or EXPECTED row changes.
`tests/test_statement.py` holds the comment and the constant together.

The T3.5 rows above were equal to a statement that was itself inexact: MB-SL's 3.5 character times at
19200 baud 8E1 are 2.0 ms (11 bits, 573 us per character), and 1.75 ms is the standard's fixed value
for faster lines.  The lab's numbers are unchanged (a receiver ends a frame after 1750 us, R5 asks
2.0 ms of silence before a request and the check accepts 1900 us, a gap inside a frame is at most
860 us); the statements and the two starter comments in `firmware/src/rtu.c` now name them for what
they are instead of calling 1.75 ms "T3.5".
