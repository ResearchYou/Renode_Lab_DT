# Journal of Ana Georgescu

## Block 1 (~min 1-20)
Read the whole statement once, then the headers, rs485.c and the sample tests. The split between pure functions and the gateway loop is sensible; the given rs485 driver timestamps every byte, so T3.5 framing is straightforward on timestamps.

Did: implemented mbap_parse/mbap_build, crc16_modbus, rtu_build, rtu_rx_byte/rtu_rx_done, rtu_check and struct rtu_rx. Used a 260-byte frame buffer, uint32 microsecond wrap-safe differences, 1.75 ms silence, and rejected exceptions whose PDU length is not 2. Ran `check`: all 11 sample tests PASS (79 typed lines, costs 20 min).

Realism notes for mentors:
- The statement says 19200 8E1 line time is not modelled and rs485_send returns instantly; real T3.5 on 19200 baud is ~1.75 ms plus local echo/silence tracking, and you would normally use the UART IDLE line or a hardware timer. Here timestamp polling is fine but students must understand why.
- rtu_check rejecting a frame only after the whole T3.5 timeout is correct for broken frames, but on real hardware a 300 ms timeout and 1.75 ms T3.5 both fit in one k_work/timer setup.
- Starter `answer_exception` builds the MBAP by hand even though `mbap_build` exists; I left it as given for the exception path since it matches the header spec.

Next block: gateway_run with two clients polled non-blocking, per-client reassembly buffers, single outstanding bus transaction with 2.5 ms pre-send silence and 300 ms reply timeout, 0x0B only on failure.

Feeling: confidence 5/5, frustration 1/5. The pure layer is clean; the interesting part is the event loop.

BLOCK DONE

## Block 2 (~min 20-58)
Did: wrote gateway.c: two non-blocking client slots polled with zsock_poll, per-client 260-byte buffer and mbap_parse reassembly, one synchronous transact at a time with 2.5 ms pre-send silence, rs485_flush, 300 ms reply deadline, rtu_rx_done/rtu_check validation, device exceptions forwarded via mbap_build, 0x0B only on timeout/broken reply. First build failed: `struct pollfd` incomplete because POSIX socket names are not enabled; switched to `struct zsock_pollfd`, which is the Zephyr-native type. Second run (seed 35239035): all 12 checks pass, 31/31, 78/78 host cases, 211 bus requests.

Notes for mentors / realism:
- `struct pollfd` vs `struct zsock_pollfd` is a cheap Zephyr-specific gotcha; real Zephyr projects enable POSIX names or use zsock_pollfd explicitly.
- The single-threaded loop serving one bus transaction synchronously is fine for level 1 and gives R14 naturally (the other client waits at most ~300 ms). Students may over-engineer with a thread and mutex; the statement's "one outstanding transaction" is the key invariant.
- The given `rs485_send` returning immediately (no line time) and byte timestamps are handed to the student, so T3.5 framing is easy here; on real hardware the 2.5 ms pre-send silence and 300 ms timeout would need a timer or k_work, and 19200 baud line time would change the gap math.
- Broken replies need the T3.5 silence to be recognized; a truncated reply is only known broken after the frame timeout, so answering within 500 ms relies on the 1.75 ms done check, not on the 300 ms request timeout. Good exercise.
- `CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000` means K_USEC(500) is one tick; polling at 500 us loops are acceptable in simulation but a real system would use UART IDLE or a deadline timer.
- Exception `0x0B` must use the request's function code, not the broken reply's function; this caught my attention during design.

Feeling: confidence 5/5, frustration 2/5 (only the pollfd compile error). Solved within budget, no hints needed.

BLOCK DONE