# Journal of Andrei Ionescu

## Block 1 (~min 5)
Read the starter and the header first, then skimmed problem.md and the host suite.
The frame codec is standard HDLC: CRC-16/X-25 (0x8408, init/final 0xFFFF), 7E/7D stuffing on
every byte between flags including FCS, and a flag closes a frame and opens the next. Wrote
ml_frame.c in one shot. The stm32-style names do not apply here, it is pure C.
Next: run the host check.

## Block 1 (~min 12)
Result: check green, 3/3 cases (ml_fcs, ml_build, ml_rx_byte).
Wrote meterlink.c: connect -> accepted (reset vs/va/vr), disconnect -> accepted, no connection
-> refused, RR/RNR updates va via ml_acked, info frames reassembled by message length,
partial request -> RR, whole read -> ml_reg_read + answer with R and S, duplicate/out-of-order
N(S) -> RR only, 2 s idle timeout in the 10 ms poll loop. Wrote it dense because the block
typing allowance is tight; feels a bit odd after clean CubeMX style but fine.
Expect: framing/connect/reads/split/sequence/ignores/once/idle-end mostly green on first run.
Next: run-twin.

## Block 1, run 1 (~min 20)
Result: 27/27, all 12 checks green on the first twin run. 343/343 host cases. 14.2 s simulated,
10.2 s CPU, well under the 80 s budget.
Feeling: confidence 5/5, frustration 1/5. Passed first try. The dense formatting bugged me a
bit (the typing allowance forced one-liners) but the logic is standard HDLC.
Note: no Zephyr APIs were needed in the end; ml_run only uses the harness wrappers. I still
would not claim to know Zephyr devicetree/Kconfig from this.
Could not test >64-byte answers under window flow control beyond sending chunks back-to-back;
level 1 only has short registers so fine.
Session over, passed. Writing feedback.

BLOCK DONE