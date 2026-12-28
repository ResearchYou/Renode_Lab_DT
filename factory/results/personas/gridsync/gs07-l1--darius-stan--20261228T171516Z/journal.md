# Journal

## Block 1 (~min 0)
Sat down, skimmed problem.md for the message table. Doing: wrote ptp_parse and ptp_build_delay_req from section 3 (big-endian parse, length/version/type checks).
Expect: native sample tests for messages pass, exchange still red.

## Block 1, run 1
Result: build green, host suite 37/56 — message parsing worked, exchange functions still stub (got 0s). Typed 39 lines, nearly hit the 40-line cap for one block.
Feeling: confidence 3/5, frustration 2/5; annoying that I burned the whole typing budget before running.
Next block: write exchange.c (start, rx, sent, sample, offset).
BLOCK DONE

## Block 2 (~min 39)
Doing: filled state.h and exchange.c — matching domain/source/seq/requester, storing t1/t2/t3/t4 and corrections, offset = (ms-sm)/2 (source: problem.md sections 2,4 and test_samples.c).
Expect: sample tests pass, host suite down to servo/quality failures.
check: all 12 sample tests ok (0 failed).
Result run 2: host suite 45/56; exchange cases now pass. Remaining failures are servo (step, sign, learns/remembers) and presumably quality.
Feeling: confidence 3/5, frustration 2/5; the "submit and read verdict" loop is slow, 33 min for that block.
Next: servo PI controller and quality flag.
BLOCK DONE

## Block 3 (~min 72)
Doing: servo steps on first offset (-offset), then PI rate = -(4*offset + integral), integral += 2*offset; quality LOCKED after 3 consecutive |offset|<800 ns (source: problem.md section 5 and run-2 failure messages).
Expect: servo host cases pass; untested quality behavior TBD.
Feeling: confidence 3/5, frustration 2/5; blind gains, will see the verdict.

## Block 3, run 3
Result: everything green — host 56/56 and all 11 twin checks pass, score 22/22. LOCKED at 1.58 s, max error 0.097 us in thermal, 100% LOCKED after 15 s.
Feeling: confidence 5/5, frustration 1/5; gains worked first try, cool sim.
Next: done.
BLOCK DONE