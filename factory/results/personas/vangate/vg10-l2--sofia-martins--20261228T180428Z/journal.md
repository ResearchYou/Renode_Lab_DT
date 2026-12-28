# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and vangate.dbc carefully. Level 2 work: three TODO(level 2) areas: gw_isotp.c (tx_next, tx_fc, stmin_us), main.c diag_thread long answer, gw_uds.c VIN and D0 01.
Wrote down what I understand:
- Response <= 7 bytes -> single frame `0L`.
- Longer -> first frame `1L LL` with 6 data bytes, total length in 12 bits, then wait flow control.
- Consecutive frame: `2N`, N=1..15,0,1..., 7 data bytes, last padded with zeros, DLC 8.
- Flow control `3S BS ST`: S=0 continue, S=1 wait, S=2 give up; BS=0 means no more FC; BS=n means wait for FC after n CFs.
- STmin: 0x00..0x7F -> ms; 0xF1..0xF9 -> (st - 0xF0)*100 us; anything else -> 1 ms.
- VIN answer: 62 F1 90 + 17 chars of WGATEVAN000000001 = 20 bytes.
- Drops answer: 62 D0 01 + 12 uint32 big-endian = 51 bytes.
Unclear/worth noting: wording "ST is the least time between two consecutive frames" - I will apply it between the consecutive frames (and after FC before first CF to be safe). Also "1L LL" notation initially looked like two nibbles; it is the 12-bit length split high nibble/low byte.
Plan: start with the pure math helper stmin_us and flow-control parser in gw_isotp.c, no run yet.
Did: implemented vg_isotp_stmin_us and vg_isotp_tx_fc (CTS/WAIT/OVFLW handling). For OVFLW I set active=false, done=true, waiting_fc=false. `typing-left` says 32 typed lines -> this block costs 21.3 min.
Feeling: confidence 3/5, frustration 1/5. The STmin table is clear; I am less sure whether "malformed" includes any non-FC PCI, I returned -2 for that. No run yet, will write tx_next next block.
BLOCK DONE

## Block 2 (~min 21)
Did: implemented vg_isotp_tx_next (SF stays as given; FF sets 12-bit length in `1L LL`, 6 bytes, offset=6, waiting_fc=true; CF uses next_sn=1..15,0..., copies up to 7 bytes, zeros rest, waits for another FC when block_size>0 and block_sent reaches it). Also implemented VIN answer (62 F1 90 + 17 bytes) and drops answer (62 D0 01 + 12 big-endian uint32).
Checked `typing-left`: 51 typed lines this block, costs 34 min. I did not start main.c because adding it would go over the 60-line hard allowance and risk losing the block snapshot.
Feeling: confidence 3/5, frustration 2/5. The code is compact but I am unsure about the zero-fill of the last CF and whether the host expects `waiting_fc` after FF; the header comment says tx_next returns 0 when done or waiting for FC, so I think yes. Next block: main.c diag_thread flow-control loop, then first run.
BLOCK DONE

## Block 3 (~min 55)
Doing: implemented the long-answer loop in diag_thread: send FF, wait on diag_fc_q (1 s timeout), handle WAIT by waiting again, OVFLW by aborting, and sleep STmin between CFs and before the first CF after FC. `typing-left`: 46 typed lines, 30.7 min.
Expect: build and native-tests green; shift may show diagnostic timing/frame issues if my FC interpretation is wrong.
Before run: run-twin now for the first time.
Result: all 14 checks passed, 23/23 points, native-tests 230/230. Diagnostic reads include VIN, drop counters, software version and unknown DID; P2 max 340 us; only 0x210/0x300/0x7e8 sent. Full log logs/run-01.log.
Feeling: confidence 5/5, frustration 1/5, and surprised it worked on the first run. I stayed careful with the STmin table and the block-size waiting, and the report shows the drop counters and VIN arrived correctly. The only wording I found ambiguous was "least time between two consecutive frames"; applying it before the first CF too did not hurt.
Next: session passed, write feedback.
BLOCK DONE

