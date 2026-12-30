# Journal of Darius Stan

## Block 1 start (~min 0)
Skimmed the problem, mostly looked at E1-E5 examples. Wrote CRC, build and rx byte parser in ml_frame.c. Still no idea what ml_run should do, meterlink.c is just a sleep. Ran check: 3 host cases passed. Typed too much (39 lines, whole block gone). Feeling okay, 3/5 confident on codec, 2/5 on the rest. Next block: write ml_run for connect/refuse/read.
## Block 2 (~min 39)
Wrote ml_run: connect/disconnect accepted, refused when no connection, reassemble 4-byte read request, reply with 81 + register + length + value, ready on partial request. My code probably has bugs with numbers or control bits. Expect maybe connect or framing green, reads maybe red.
Result: 22/22 all green first run! Cool sim tho. Confidence 5/5. Next: done.
BLOCK DONE

