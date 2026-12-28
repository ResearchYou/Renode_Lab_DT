# Journal of Andrei Ionescu

## Block 1 (~min 0)
Read the starter first: level 1 is all there, main.c has the TODO(level 2) in diag_thread. Then skimmed problem.md level 2 section. Need three functions in gw_isotp.c (FF/CF, flow control, STmin), two UDS reads (VIN and drops), and the diag_thread multi-frame loop with BS/STmin/WAIT/OVFLW.
Wrote all of it in one go: FF with 12-bit length + 6 bytes, CF with 7 bytes and SN wrap, BS tracking; FC handles CTS/WAIT/OVFLW and stores BS/STmin; STmin maps 00..7F to ms, F1..F9 to 100us steps, else 1ms. diag_thread sends next frame, waits on diag_fc_q, applies wait_until(last_tx + stmin) before each CF. VIN and drops responses big-endian.
Feeling: confident 4/5. This is standard ISO-TP, same as the bootloader I wrote last year.
Next: run-twin and see what native-tests says.

## Block 1, run 1 (~min 31)
Result: everything green first try: 230/230 host cases, all 14 shift checks, 23/23 points, UDS max latency 340 us, CFs for VIN/D0 01/D0 02 all accepted including WAIT then CTS and BS/STmin. Total time 31.1 min because I typed 109 lines over the 70-line pace, costing 31 min.
Feeling: 5/5 satisfaction, 2/5 for tooling. Felt like a normal ISO-TP sender, nothing hard. Renode output is clean enough, but the "typed lines" budget punishing a 109-line one-shot edit is annoying; in Keil I would have just written the file. Zephyr devicetree/Kconfig still looks overdone for a gateway this size, though I did not need to touch it.
Next: done. Run passed, session over.

BLOCK DONE

