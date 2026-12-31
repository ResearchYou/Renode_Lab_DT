# Journal of Sofia Martins

## Block 1, start (~min 0)
Read `problem/problem.md` carefully. I wrote down the frame format and equations before coding.

Frame: `7E | addr | control | info(0..64) | FCS_lo | FCS_hi | 7E`.
- FCS is CRC-16/X-25: poly `0x1021` reflected = `0x8408`, init `0xFFFF`, reflect in/out, final XOR `0xFFFF`, over addr..info. Check value over ASCII `123456789` is `0x906E` (E1). I will verify my loop against E1.
- Stuffing: `7E -> 7D 5E`, `7D -> 7D 5D`. Frame between flags with wrong check, <4 or >68 bytes, or ending in 7D is ignored.
- One flag can end a frame and open the next.

Jargon I had to look up: HDLC, FCS (frame check sequence = CRC), N(S)/N(R) send/receive numbers modulo 8, RR=ready (`...0001`), RNR=not ready (`...0101`), RR/R0/... abbreviations in logs. Terms table explains them. "void", "noise" also from terms.

Control bytes: connect `93`, disconnect `53`, accepted `73`, refused `1F`, info `N(R)<<5 | N(S)<<1`, RR `(N(R)<<5)|1`, RNR `(N(R)<<5)|5`.

This block: write the three pure functions in `firmware/src/ml_frame.c` and check against host examples.

Feeling: confidence 3/5 on the CRC maths, 2/5 on the C bit masks. Next: ml_fcs first.

## Block 1, check 1 (~min 31)
Doing: wrote `ml_fcs`, `ml_build`, `ml_rx_byte` (state machine with flag/escape handling and FCS check on closing flag), plus `ml_may_send`/`ml_acked` from the comments. Used the checked CRC loop with `0x8408`, start `0xFFFF`, final XOR.
Expect: all 3 host cases pass.
Result: `check` passes: ml_fcs_examples, ml_build_examples, ml_rx_byte_examples, 3 passed 0 failed. Typing was 46 lines, so this block cost 30.7 minutes.
Feeling: confidence 4/5, relief 4/5. The stuffing worked first try thanks to example E2. Frustration 2/5: I typed more than the 30-line pace and the block cost extra time; I must keep code chunks smaller next block.
Next: write `ml_run` in `meterlink.c`: connect/disconnect/refused, request reassembly, answers, then sequence and timers.

BLOCK DONE

## Block 2, run 1 (~min 31)
Doing: wrote `ml_run` in `meterlink.c`. Notes before coding:
- Connection state false at start; connect sets connected, resets S=0, R=0, stores max info from connect byte 2, sends accepted with the connect's 2 info bytes (ctrl 73). Disconnect sends accepted empty (ctrl 73, len 0) and ends connection.
- When disconnected: info (`ctrl & 1 == 0`) or RR/RNR -> refused `1F`.
- Request reassembly: message is `op, length, body`, so read request total is `2 + msg[1] = 4` bytes (`01 02 reg_hi reg_lo`). Each new info frame must have N(S)==vr; then vr++, append. If incomplete send RR with R=vr; if complete read register, build answer 5-byte header + value, control `(vr<<5)|(vs<<1)`, then vs++ and reset message.
- Repeated frame (N(S)!=vr) -> send RR with current R only, no register read, no new answer.
- Idle: if connected and 2,000,000 us since last good addressed frame -> connected=false (timers in us, uint32). ml_byte_get waits 10 ms so the timeout check runs without busy-spinning.
Expect: builds, framing/connect/reads/split/sequence/ignores/once/idle-end mostly green. I am unsure about exact RR timing versus answer on split frames and whether "ready" before answer is accepted/needed.
Feeling: confidence 3/5, nervous about the 100 ms limits and whether accepted for disconnect should carry 0 info bytes. Next: run-twin.

## Block 2, run 1 result (~min 61)
Result: run-twin passed everything on the first try: 12/12 checks, 27/27 points, pass. Including R15 idle-end and R14 repeated request. Host suite 473 of 473 cases right. Typing 45 lines, block cost 30 minutes.
Feeling: surprised and happy, confidence 5/5, relief 5/5. I had expected at least the split/repeated handling to need a second attempt. I double-checked the 2 s timer units before running because microseconds in a `uint16` would have overflowed every 65 ms; using `uint32` fixed it before the run.
Next: the lab is passed; write feedback.json as requested.

BLOCK DONE