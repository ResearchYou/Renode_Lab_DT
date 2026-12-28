# Journal of Ana Georgescu

## Block 1 (~min 0-20)
Read problem.md completely once, then headers, starter, tests. This is a straight Modbus TCP<->RTU gateway; task statement is precise, almost a spec sheet.
Wrote mbap.c (parse/build), rtu_rx.h (buf[260], len, last_us; zero = empty), rtu.c (CRC 0xA001/0xFFFF, rtu_build, rx_byte with 1750 us gap reset, rx_done, rtu_check with CRC/unit/function and 2-byte exception PDU). 77 typed lines.
Ran `check`: all 11 sample tests PASS.
Realism notes for mentors:
- T3.5 is quoted as 2.0 ms but receiver frame end is 1.75 ms; gateway must leave 2.5 ms so the 250 us sliver is invisible, but students will trip on the two different numbers.
- rs485_send busy-polls uart_poll_out and spins on uart_irq_tx_complete; on real hardware you would use the TX-done IRQ or DMA, and blocking in poll while the second TCP client talks is only OK at these tiny frames. Also 19200 8E1: 11 bits/char = 573 us, math checks out.
- rtu_check accepts a 2-byte PDU for a normal reply; okay as a pure framing check, function-level validation is not the gateway's job.
Feeling: confidence 5/5, frustration 1/5 (hardware notes in starter are suspiciously clean).
Next block: gateway.c with two client buffers, MBAP stream parse, rs485 transact with 2.5 ms silence, 300 ms timeout, 0x0B on failure, single bus transaction at a time (no blocking poll loop during 300 ms wait, or R14 fails).

BLOCK DONE

## Block 2 (~min 20-60; typing hit the 160-line allowance, block charged 40 min)
Wrote gateway.c: two client slots with own 520-byte stream buffers and mbap_parse loop (handles split/multiple ADUs per recv), single event loop with zsock_poll over listener + both clients, synchronous transact() with 2.5 ms bus-silence wait (flushing stale bytes), 300 ms reply timeout, rtu_rx + rtu_check, 0x0B on failure via answer_exception/mbap_build, device exceptions forwarded unchanged, one bus transaction at a time.
Realism note: while transact waits 300 ms for a dead unit the loop is not reading TCP; that only works because the second client's worst case is 300 ms + 150 ms = 450 ms < 1.2 s (R14). On real hardware I would I/O-poll the sockets inside the wait, but the serial bus is the bottleneck anyway. Also rs485_send busy-polls uart_poll_out, and we busy-wait for inter-frame silence with k_busy_wait(100); in Zephyr I would normally use a timer or k_sleep, but tick is 500 us here and that would push the silence to 3 ms and add latency per transaction.
Typing-left said 160/160 exactly after trimming gateway.c. Note to self: split large files across blocks next time.
Result (run 1, CG_SEED=865848903): PASS 31/31, 12/12 checks, 78/78 host cases first try. No compiler warnings visible, simulation reached 32.5 s.
Notable: the starter's quirks (single client, blocking recv, never touching bus) are clearly labelled, so the fix path is obvious for an experienced Zephyr dev. Student pain points will be: (1) partial TCP reads and multiple ADUs per recv, (2) the 2.5 ms silence wait and stale-byte flushing, (3) not blocking the other client for 300 ms on a dead unit, (4) checking CRC/address/function and not forwarding broken frames, (5) distinguishing device exception 0x04 from gateway 0x0B. The 1.75 ms vs 2.0 ms T3.5 wording is the main spec trap.
Feeling: confidence 5/5, frustration 1/5. Realism: good lab, slightly sanitized hardware behaviour. Timing is realistic for the serial side; the busy-wait in the given rs485_send is the only thing I would change on a real product.
Session done; writing feedback.json.

BLOCK DONE

