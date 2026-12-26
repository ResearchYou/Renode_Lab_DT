# Journal of Ioana Popescu

## Block 1 (~min 0-40)
Read the problem statement top to bottom, then the headers and starter files. I recognized the CCSDS header layout from the table: bytes 0-1 have version/type/APID, bytes 2-3 sequence flags 3 and the 14-bit count, bytes 4-5 length = data bytes - 1. I wrote `ccsds.c` first (source: problem.md "Packet layouts"), including `ccsds_parse` returning 0 only when length + 7 == n. Then I copied the field order from the HK table into `housekeeping.c` (source: problem.md "Telemetry housekeeping HK").
Expect: build passes; host tests for ccsds and hk pass, the telecommand and modes tests will still fail because those files are empty. I know it's early to run, but I want to see the error format.
Feeling: confidence 2/5, a bit nervous about the MAC and the mode state machine. The bit packing for the header made me think twice.
Result: build green, `ccsds` and `hk` cases pass, 24/66 host cases right. The telecommand cases all return 1 (still the empty starter function), so the bench checks were not run.
Feeling: confidence 2/5, frustration 2/5. At least the header code seems right, but I typed 43 lines and the block cost 34 minutes — I need to be more careful with the typing pace.
Next: write `telecommand.c` and `modes.c` in the next block.

## Block 2 (~min 34)
Wrote `telecommand.c` following the check order in the statement (source: problem.md "Telecommand checks in order"): length+parse, APID, MAC via `hmac_sha256` over bytes 0-11, window check as wrapping `(c - last - 1) < 64`, opcode, then SET_MODE state. I update `last_counter` after the window passes so codes 0, 5 and 6 are spent. Wrote `modes.c` with SAFE trip on `eps_new && soc < 80`, leave via `leave_safe`, calm/fast counters only on `rate_new`, and the switch table (source: problem.md R7-R10 and starter comments).
Expect: host suite all green now, bench checks should run.
Feeling: confidence 3/5, still unsure whether the MAC comparison and out fields are exactly what the tests expect.
Result: after removing a few lines to fit the 50-line allowance, the run went through. 61/66 host cases pass! The only failures are tc-bad-length-short/long/field and tc-bad-apid(+mac): e.g. `tc returned 1, 0, 0, 0, 55849`. My code only fills out->counter/opcode/arg after the length and APID checks, but the comment says "When n >= 12 fill" — it looks like the tests want the raw fields filled even when length/APID fail. tc-bad-length-tiny passes because n < 12.
Feeling: confidence 3/5, frustration 2/5. So close, and the twin was busy for 45 minutes which wasted waiting time (not counted). The blank-line cleanup was rejected because blank lines apparently don't count; I had to merge code lines.
Next: move the out field fill before the length/APID checks, then run again.

BLOCK DONE

## Block 3 (~min 74)
Moved the `if (n >= 12)` block that fills `out->counter/opcode/arg` above the length and APID checks, so it always fills for n >= 12 (source: host_tests.log failure messages and starter comment).
Expect: all 66 host cases pass and the bench checks finally run.
Feeling: confidence 3/5, still worried about what the bench will say about timing and switches.
Result: 66/66 host cases pass, and every bench check is green! R1 worst 19 ms, R3 worst 95 ms, R4 worst 52 ms, R7 worst 25 ms, R8 worst 25 ms, R10 worst 25 ms, 0 foreign frames, longest 0x200 gap 500 ms, max 20 frames/s. Run passed 24/24, verdict pass.
Feeling: confidence 5/5, very relieved. The only scary part was the host test detail about when `out` gets filled, and the 45-minute twin queue.
Next: session done, write feedback.

BLOCK DONE

BLOCK DONE

