# Journal of Ioana Popescu

## Block 1 (~min 0)
Read problem.md once, then read the starter and tests. Wrote ml_fcs (CRC from the polynomial description), ml_build with byte stuffing, ml_rx_byte with flags/escape/check, and the two L2 helpers. Ran `check`: all 3 host cases green (ml_fcs, ml_build, ml_rx_byte). I typed 44 lines, a bit over my 25-line pace, so this block cost 35 min. Feeling: confidence 3/5, relieved the codec passes. Next: write ml_run in meterlink.c for connect/disconnect/refusal and reads.
BLOCK DONE

## Block 2 (~min 35)
Doing: wrote ml_run: connect/disconnect accepted, refuse when not connected, reassemble read request, RR on split, answer with reg value, sequence numbers modulo 8, ignore non-own address, 2s idle timeout with 10 ms ml_byte_get waits (source: problem.md rules R2-R7, R14, R15).
Expect: framing/connect/reads/split/sequence to pass, maybe repeated/idle issues.
Result: run 1 passed everything, 27/27 points, 12/12 checks! I was surprised it worked first try. Feeling: confidence 5/5, very relieved (and a bit proud). Next: done, write feedback.
BLOCK DONE

