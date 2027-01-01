# Journal

## Block 1, min 0
Read the starter first: tk_io.c is the given HAL-ish layer (Zephyr msgq, UART IRQ), main.c starts tk_run in a thread.
Then skimmed problem.md: it's an MS/TP-style token bus, level 1 only, two files to write.
The structs and helpers are given; the frame format and CRCs are spelled out exactly, so no need to guess.
Andrei's take: this is STM32-style bare-metal protocol work inside a thin Zephyr wrapper. No HAL names needed, good.

Plan: write tk_frame.c (CRC-8 header, CRC-16 data, build, rx state machine with 60 ms gap rule and oversized-frame skip), run `check` (free), then the node state machine.

## Block 1, check
Doing: wrote the whole codec in one go: reflected CRC-8 poly 0x81 init 0xFF, CRC-16 0x8408 init 0xFFFF, frame build with inverted checks, and a byte-state rx parser with 60 ms gap timeout and skipping frames with len > 16 (count data + 2 check bytes, deliver nothing).
Expect: all 18 host cases pass.
Result: 18/18 PASS, first try. The skipped-frame test (300-byte frame with a token inside) and the doubled-0x55 resync case both pass.
Feeling: confidence 5/5, frustration 1/5. Wrote 112 lines (costs 32 min), a bit more than pace because I formatted the CRC loops on separate lines.
Next: turnkeeper.c node state machine: parse frames, answer polls, answer fast requests inline, Reply Postponed for slow points with a worker thread for the 300 ms reads, and on token send at most one data frame (deferred value or outbox report) then pass token to successor.
BLOCK DONE

## Block 2, run 1 (~min 61)
Doing: wrote turnkeeper.c. Main loop blocks on tk_bus_get K_MSEC(1), parses frames, dispatches on dst==me. Token -> send at most one ready deferred answer (else queued report), then token to successor. Poll -> poll reply. Request: fast point read inline and answered with type 6 `81 point tag hi lo`; slow point -> type 7 Reply Postponed at once and hand the point to a lower-priority worker thread via k_msgq, which reads it (300 ms sleep) and marks the slot ready. Deferred slot matched to worker job by slot index.
Expect: builds; frame-check/ignores/turn/token/poll/reply/postponed/deferred/outbox/one-frame/frame-gap should pass. Possible weak spots: inline fast read blocking the main loop, and 1 ms polling cost for idle.
Result: PASS, 38/38 points, 16/16 checks, seed 103616396, first try. Idle 2% (limit 50%), busy 2.1%. All checks green: token timing, poll answer, fresh value reply, postponed + deferred, outbox, one-frame, frame-gap.
Feeling: confidence 5/5, frustration 0/5. Exactly what I expected from a clean state machine; the Zephyr layer is just k_msgq/k_thread/k_thread_create and k_msleep under tk_point_read, nothing surprising. The only thing that felt un-STM32 was no HAL names, just raw register reads hidden in tk_io.c, which is actually nicer.
Next: nothing to fix. Done in 61 min of the 180.