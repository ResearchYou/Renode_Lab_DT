# Journal of Cristian Neagu

## Block 1 (~min 8)
Did: filled in ptp_parse/ptp_build_delay_req, exchange state machine (source/domain/seq/requester checks), offset formula, PI servo (step first, then Kp=2 Ki=1), quality after 4 small offsets (<500 ns).
Expect: sample tests pass; twin may acquire slowly or quality may flap.
Feeling: confidence 3/5, tired but pattern-matching the spec. Let's run check first.
Result: I overtyped this block (96 lines, charged 38 min). Reverted quality.c for now to fit allowance. `check` compiles and all sample tests pass on first try — parser, exchange, ms/sm and offset all green. Quality is still UNSYNC.
Feeling: confidence 4/5, annoyed the typing budget ate so much time.
Next: implement quality_update, then run twin and see acquire/accuracy.

## Block 2 (~min 38)
Did: implemented quality_update, LOCKED after 4 consecutive offsets under 500 ns, drop otherwise.
Expect: sample tests still green, twin should acquire and hold; maybe servo oscillates or quality flaps.
Feeling: confidence 3/5, just want green checks fast.
Result: first twin run PASSED 22/22, all 11 checks, 56/56 host cases. LOCKED at 7 s, max error 0.398 us while locked.
Feeling: confidence 5/5, 2 a.m. pizza time. The typing budget was the only annoying part; the report was easy to read.
BLOCK DONE
BLOCK DONE

