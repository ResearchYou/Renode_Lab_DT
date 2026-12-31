# Journal of Andrei Ionescu

## Block 1 (~min 5)
Read the starter: ml_frame.c and meterlink.c are stubs, ml_io.c does the UART and register access. Read problem.md quickly: it's HDLC-like framing, CRC-16/X-25, connect/accepted/refused, read request 01 02 reg_hi reg_lo, answer 81 reg_hi reg_lo len_hi len_lo + value, split requests, repeated requests, 2 s idle timeout.
Doing: wrote the whole frame codec in ml_frame.c: reflected CRC 0x8408 with init/xorout 0xFFFF, build with 7E/7D stuffing, rx state machine that drops short/long/bad-FCS/escaping-at-flag frames. Also filled ml_may_send/ml_acked even though tests default LEVEL 1 says L2, they were trivial.
Expect: host suite green.
Result: all 3 host cases passed on the first try (ml_fcs_examples, ml_build_examples, ml_rx_byte_examples). check took about a minute.
Feeling: confidence 4/5. The CRC and stuffing were straightforward. Annoyed I don't have a normal IDE project here, no debugger, just check/run-twin, and it charged me 22 min for 78 typed lines.
Next: write ml_run in meterlink.c: connect/accepted, refused, reassembly, answer with ml_reg_read, sequence numbers, duplicate request, 2 s idle timeout.
BLOCK DONE

## Block 2 (~min 25)
Doing: wrote meterlink.c: state machine with connect->accepted (reset vs/va/nr), disconnect->accepted, refused when not connected for info/RR/RNR, reassembly buffer for split requests, ready ack with R=nr after each partial frame, answer 81 reg_hi reg_lo len_hi len_lo + value via ml_reg_read with S=vs, R=nr, modulo-8 tracking, duplicate send number -> ready only, 2 s idle timeout in the 50 ms byte_get timeout path. Also added window/RNR gating and segmentation of long answers.
Expect: builds, host tests still green, most checks maybe pass first run. Risk: exact sequence on repeated frames and idle-end.
Feeling: confidence 3/5, this is the kind of state machine where one off-by-one in R/S ruins sequence. No debugger here, just the report.
Result: first twin run PASSED everything, 27/27, 12/12 checks, simulation reached 13.6 s with ~9.9 s wall time. All R1-R15 checks green: framing, connect, reads, split, sequence, ignores, once, idle-end.
Feeling: confidence 5/5, vindicated. Two blocks, one run. Not a fan of the check/run-twin workflow charging me 38 minutes for 135 typed lines when the actual run took 10 s, but it worked.
Next: done, session passed.
BLOCK DONE

