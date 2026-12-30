# Journal of Ana Georgescu

## Block 1, before run 1 (~min 0)
Read the whole statement once, then the starter. It is a textbook HDLC-like window exercise; nothing exotic for an embedded C engineer, though I have never touched Renode. Implemented `ml_may_send` as `((vs - va) & 7) < window` and `ml_acked` as the modular distance from `va` if it is within `(vs - va) & 7`, else 0 (source: problem.md "ml_may_send / ml_acked" and E6). In `meterlink.c` I kept the level 1 machinery and added: announced window/max field from connect, a send queue of window-sized I-frames with retransmission copies, pump on request/ack/ready, RNR pause/resume from `va`, 200 ms retransmit timer, duplicate I-frame -> RR without a new `ml_reg_read`, and a 2 s inactivity disconnect checked on a 10 ms poll. Host `check` is green (5/5). Expect a graded run mostly green; my main uncertainty is the exact boundary of the idle check and whether any plan step requests while an old answer is still outstanding.

## Block 1, after run 1 (~min 14 wall, 28.2 min charged)
Result: 44/44, all 18 checks green on the first twin run. Seed 1654284178, window 1/3/4, maxi 32/42/33, long answers 822/650/658/649/618 bytes, lost I-frame, lost ack, RNR, duplicate request, bad FCS/foreign/cut noise, long and short silences, mute then probe. Host check 5/5. Twin wall 12.6 s (virtual 34.3 s).
Feeling: confidence 5/5, satisfaction 4/5. It was too clean for a senior Zephyr person, but the protocol has real traps for students.
Mentor notes (realism / what students will struggle with):
- Realism: the UART sends every byte instantly after the interrupt reads it (my 8-byte accepted frame has 7 RX bytes at the same microsecond, 308995-308997). On a real 38400 baud half-duplex optical port that would be ~2.1 ms and turn-around matters; the README admits this, good.
- Realism: the initial poll loop with `ml_byte_get(10000)` is a busy-ish 100 Hz thread; fine on the twin, but in Zephyr I would use a `k_timer`/`k_work` or `k_msgq_get` with the exact next deadline instead of polling. The starter hides the ISR queue behind `ml_byte_get`, which is reasonable for a teaching harness.
- Realism: `ml_send` takes `irq_lock()` around `uart_poll_out` for a whole frame; at 38400 baud that would block interrupts for tens of milliseconds, bad on a real STM32. On the twin it costs nothing. A mentor should point this out rather than let students copy it as production style.
- Realism: `ml_reg_read` returns 0 if bit 31 is clear; protocol code silently sends an answer with length 0. On real hardware a busy latch would be worth a retry.
- Student traps: (1) N(R) on I-frames as well as RR/RNR — forgetting to process acks carried by request frames; (2) restarting the retransmit timer on a duplicate ack or while RNR; (3) `ml_acked` when nr == vs (valid ack of all) vs nr beyond vs (0) via modular distance; (4) duplicate request must still process its N(R) before sending RR and must not call `ml_reg_read` again; (5) the 2 s idle rule is tested after a 3.1-3.5 s silence followed by a request with no connect — the starter refuses only disconnected info/ready so it needs the association teardown; (6) R12 resends from the ready's R and then continues the message, not just resend.
- I used no hints; nothing in the twin behaved unlike real hardware in a way that blocked the task.
Next: check the report if the harness asks for feedback.

BLOCK DONE

