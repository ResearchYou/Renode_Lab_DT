# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Doing: read the starter files first (mbap.c, rtu.c, rtu_rx.h, gateway.c, headers, rs485.c). Skimmed problem.md after. This is Zephyr, not CubeMX; no HAL names. The pure functions are straightforward CRC/framing, I know Modbus RTU from CANoe/DBC work. I'll write mbap.c, rtu.c and rtu_rx.h in one go, then use `check` before touching gateway.c.
Expect: sample host tests pass.
Feeling: confidence 4/5, frustration 2/5 (Zephyr socket API is zsock_*, poll is zsock_poll, not POSIX).
Result: all 11 sample checks PASS on the first compile (typing-left says 67/140 typed lines, block costs 20 min).
Feeling: confidence 5/5. The framing/CRC is the easy part; next block is the gateway state machine with zsock_poll and the 300 ms bus timeout.
Next: rewrite gateway.c with two clients, per-client buffers, one outstanding bus transaction, 2.5 ms silence before send, 300 ms reply timeout.
BLOCK DONE

## Block 2, run 1 (~min 45)
Doing: wrote gateway.c in one go: per-client 520-byte buffers, zsock_poll over server + 2 clients, mbap_parse loop for split/coalesced TCP requests, transact() waits 2.5 ms bus silence with k_busy_wait, flushes RX, sends one RTU frame, collects reply with rtu_rx up to 300 ms (rs485_get in 500 us slices), rtu_check then forwards PDU or answers 0x0B.
Expect: build might complain about zsock types, then hopefully most simulation checks pass. Nothing from the STM32 HAL here, all Zephyr.
Feeling: confidence 3/5, frustration 3/5. I typed more than 70 lines this block so it will cost 40 minutes, fine, finishing fast matters more.
Result: it built first try, 78/78 host cases, and all 12 simulation checks green, score 31/31, verdict pass. One hour of character time. I expected at least a fight with zsock_poll or the reply timeout, but the whole thing worked. Honestly the lab was well specified; the awkward part was remembering it is zsock_poll and ZSOCK_POLLIN and that there is no POSIX pollfd. Easy to put Zephyr on the CV after this afternoon.
Feeling: confidence 5/5, frustration 1/5. Done.
BLOCK DONE