# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md and the starter. Level 2 is the ISO-TP TX side: `vg_isotp_tx_next`/`vg_isotp_tx_fc`/`vg_isotp_stmin_us`, the long-answer path in `diag_thread`, and two UDS reads (`F190` VIN, `D001` drops). Level 1 code already looks sane at a glance. Notes: `diag_fc_q` buffers FC frames, `on_body` routes `0x7E0` into `handle_diag_rx`, which already separates FC (PCI 3) from request frames and sends FCs for our RX side. Plan: implement isotp TX + UDS reads + diag_thread loop in one pass, then run-twin.

## Block 1, run 1 (~min 8)
Doing: implemented FF/CF generation with BS and waiting_fc, FC parsing (CTS/WAIT/OVFLW), STmin conversion (00-7F ms, F1-F9 100 us steps, else 1 ms), both UDS reads (F190 20 bytes, D001 51 bytes big-endian), and the diag_thread loop: drain stale FCs, send SF/FF, wait on diag_fc_q, space CFs by STmin. Note for mentors: `vg_isotp_tx_fc` rejects a non-FC or non-waiting state with -2; S=2 aborts the transfer and the next request does not see the stale FC.
Expect: native-tests green; uds-session/uds-read/uds-timing pass. Anything failing will probably be timing around STmin or the tester's BS.
Feeling: confidence 4/5, frustration 1/5.

## Block 1, run 1 result (~min 27)
Result: all 14 checks passed (23/23), native-tests 230/230, shift seed 1614975739, UDS max latency 340 us, 0x7e8 frames 40. STmin handling, BS/WAIT/OVFLW and stale-FC drain behaved correctly with the tester's randomized FC timings.
Mentor notes: the task is realistic for a Zephyr/ISO-TP engineer but the starter hides the tricky parts in `handle_diag_rx` (it already classifies FC vs request); students will most likely get STmin wrong for 0xF1..0xF9, forget to apply STmin after FF, or fail to clear a stale FC after S=2. The twin's CAN timing (sub-millisecond P2) is more forgiving than real hardware; on real CAN with a loaded mailbox, P2 needs the send path kept off the dispatching thread. Also `vg_isotp_tx_fc` needs a state check so a late FC does not mutate a completed transfer.
BLOCK DONE

