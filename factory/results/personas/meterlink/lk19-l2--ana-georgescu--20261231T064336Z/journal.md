# Journal of Ana Georgescu

## Block 1, min 0-? (before run 1)
Read problem.md and renode/README.md once. Starter is clean level-1 codec; level-2 stubs are `ml_may_send`/`ml_acked` and the window/timer/RNR logic in meterlink.c.
Implemented:
- `ml_may_send`: outstanding = (vs-va)&7 < window.
- `ml_acked`: distance (nr-va)&7, valid only if <= (vs-va)&7 and nonzero.
- meterlink: announced window (clamp 1..4) and max_info (clamp <=64); answer chunked at max_info; per-S frame store for retransmission; send burst fills window on request/ack; RNR pauses, RR resumes from its R then continues; 200 ms retransmit timer restarted on send or advancing ack; duplicate N(S) -> RR only; 2 s idle ends association quietly; disconnect replies accepted.
Host suite LEVEL=2: 5/5 passed (source: check output).
Expect: likely all checks green or a timing detail around timer/RNR.
Realism notes so far: starter treats RNR/RR identically (is_s) and arms idle only after connected check; fine. Emulator byte TX takes zero time, so 25 ms burst limits are trivial here — on real 38400 baud a 68-byte frame is ~18 ms, a 4-frame burst ~70 ms, so R10/R12 "last within 25 ms" would need care on hardware; also `ml_send` holds irq_lock across a whole frame poll_out (blocking UART with IRQs off) which would drop RX bytes at 38400 baud if the ISR is masked that long — worth flagging to students.
Next: run-twin.

## Block 1, after run 1 (~min 28, 1 run used)
Result: 44/44, 18/18 checks pass on seed 276684535; simulation 33.9 s virtual, 13.5 s CPU.
Feeling: confidence 5/5, frustration 1/5. No hints needed.
Mentor notes for the lab:
- The core level-2 logic is clear and the checks match the statement; a strong Zephyr engineer can finish in one pass. Students will struggle most with the modulo-8 arithmetic in `ml_acked` (why 3 after 2 from va=6 is 0, not 5) and with keeping the retransmit timer governed by "send or ack moves forward", not every received frame.
- Second trap: remembering to process N(R) before the duplicate-N(S) check, and RNR's N(R) still acknowledges.
- Realism issues: (1) `ml_send` wraps the whole frame in `irq_lock` and uses `uart_poll_out`; at 38400 baud a 68-byte frame holds interrupts off ~18 ms, which would overrun the USART RX FIFO on real nRF/STM32 hardware. On the twin bytes take zero time so it passes. (2) R10/R12's "last byte within 25 ms of first" is trivially met on the twin (~0 time) but a full window burst on real 38400 baud takes tens of ms; students should know the twin hides wire time. (3) `ml_byte_get` blocking relies on k_msgq timeout, good practice; polling fails CPU budget.
- Minor: level-1 starter arms idle only for connected frames and answers refused without touching idle; fine, but students copying starter patterns may miss that a foreign frame must not refresh the idle timer (R15 says "good frame for you ... your address").
Done: all checks pass, stopping here.

BLOCK DONE

