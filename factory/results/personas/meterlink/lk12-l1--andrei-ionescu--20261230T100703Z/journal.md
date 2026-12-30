# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first (main.c, ml_io.c, ml_frame.c stubs) and then skimmed problem.md. Feels like a standard HDLC-ish framing exercise. Wrote ml_frame.c in one go: CRC-16/X-25 from the starter comment, byte stuffing for 7E/7D, a byte-at-a-time rx state machine, and the two modulo-8 window helpers. Expect host suite green (or a silly typo). Next: check, then meterlink.c.
Result: `check` green on first try: ml_fcs, ml_build and ml_rx_byte examples all pass. 91 typed lines cost 26 minutes this block.
Feeling: confidence 5/5, frustration 1/5. Toolchain works, no HAL nonsense.
Next: write ml_run in meterlink.c (connect/disconnect, refused, reassembly, answers, R/S numbering).

BLOCK DONE

## Block 2, run 1 (~min 26)
Wrote meterlink.c: connect/disconnect answered with accepted (0x73), refused (0x1F) when not connected, info frames acknowledged with ready, split request reassembled in a buffer and answered with an 81 message from ml_reg_read, R/S modulo 8 on ready/info frames, poll with 10 ms timeout in ml_byte_get. Expect framing/build/host green; maybe something around accepted control byte or refusing ready frames. Running the twin.
Result: 22/22, all 10 checks pass on the first run. 415/415 host cases, simulation reached 7.81 s.
Feeling: confidence 5/5, frustration 1/5. Two files, one run, done.
Next: session finished; write feedback.

BLOCK DONE

