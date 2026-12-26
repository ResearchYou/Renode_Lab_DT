# Journal of Darius Stan

## Block 1, run 1 (~min 0)
Doing: read problem.md examples and the TODO files. Wrote ptp_parse (bytes -> struct, big-endian) and ptp_build_delay_req. This is a lot of bit shifting for me; hope I got the offsets right (source: problem.md section 3).
Expect: build ok, maybe some parse checks green.
Result: build green (2/22 points). Host suite 33/56; parse checks fail because I forgot to divide correction by 65536 (read the glossary only after seeing it) and time_ns is zero for Sync/Announce — grader seems to want time parsed for every message with a 10-byte time body. Exchange cases still fail, exchange.c is empty.
Feeling: confidence 2/5, frustration 3/5. Should have read the whole glossary.
Next: divide correction, parse time for all types, then exchange.c.

## Block 2, run 2 (~min 20)
Doing: fixed correction /65536 and parse time for all types (source: run 1 report output). Wrote exchange.c matching Sync/Follow_Up/Delay_Resp with source, seq, requester checks, and offset (ms-sm)/2 minus asymmetry (source: problem.md sections 2, 4, glossary).
Expect: parse checks go green; exchange cases mostly green; remaining failures in servo/quality.
Result: 45/56 host cases now pass. All parse and exchange cases green, including foreign-message ones. Remaining failures: servo-first-offset, servo-ahead-step, servo-ahead-direction, servo-ahead-learns, servo-ahead-remembers (11 total incl. quality cases).
Feeling: confidence 3/5, good progress, but the servo is the scary math part.
Next: write servo PI with one-time step, then quality.

## Block 3, run 3 (~min 10)
Doing: wrote servo: first offset steps by -offset, then PI rate u = -(2*offset + 0.5*integral), integral adds offset*0.125 s (source: problem.md section 5, glossary PI). Quality locks after 2 small offsets under 700 ns.
Expect: servo cases green, quality maybe green; first host suite pass.
Result: everything green! 56/56 host tests, 11/11 checks, 22/22 points, all three nodes locked, largest error 0.698 us while locked.
Feeling: confidence 5/5, relieved. The twin is cool once it turns green.
Next: done.

BLOCK DONE

