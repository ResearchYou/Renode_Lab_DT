# MeterLink: a smart meter's service port (design)

An inspector's handheld reader plugs into the service port of a three-phase electricity meter and reads registers by number. Some registers are a few bytes, the load profile is some hundred. The cable is bad and frames get lost, the reader has a small buffer and sometimes says "not ready", and the inspector may walk away without saying goodbye. The participant writes the meter's firmware: the codec in `src/ml_frame.c` and the protocol loop `ml_run` in `src/meterlink.c`. The instructions are the statements of [level 1](../ide/problem/problem.md) and [level 2](../levels/2/problem/problem.md); this document explains the design for an instructor, and the evidence is in [INSTRUCTOR.md](INSTRUCTOR.md).

## Parts and trust

```
  plan from ML_SEED (link.draw)
       |  steps, register values
       v
  ReaderPeer.cs (trusted) -- reader.log --> link.evaluate
       ^  USART2
       v
  STM32F4: firmware (student: ml_frame.c, meterlink.c)
           harness: main.c, ml_io.c, include/meterlink.h, prj.conf, overlay, CMakeLists.txt
           register window at 0x50000000 -- the model's register table
  console (uart4): not graded
```

`ReaderPeer.cs` is the trusted handheld reader and behaves as `link.Sim` in `trusted/model/link.py` [SPEC section 2; docs/TRUSTED.md]. It plays a plan drawn from `ML_SEED` and writes `reader.log`, one line per reader byte (`TX`), firmware byte (`RX`), plan step, fault, register `READ`, 100 ms `STAMP` and `END` [SPEC section 2; docs/TRUSTED.md]. The firmware reaches the register table through `ml_reg_read`, which writes the request register at offset `0x004`, reads ready and length at `0x008` and reads value words at `0x100 + 4*i` in the window at `0x50000000` [docs/TRUSTED.md]. The register values are drawn from the seed, the register and the reader's request number, so a cached answer is wrong on the next read [SPEC section 4].

The grader trusts the harness files (`src/main.c`, `src/ml_io.c`, `include/meterlink.h`, `prj.conf`, the overlay, `CMakeLists.txt`), replaced before the build; the plan and register table, drawn before the pod; `reader.log`, written by the reader; and the finish marker `ML_PEER_FINISHED` in `renode.log` [SPEC section 7; docs/TRUSTED.md]. The participant writes only `src/ml_frame.c` and `src/meterlink.c`. The console is not graded and no check reads it [SPEC section 2].

## The protocol in brief

A frame is `7E`, address, control, 0 to 64 bytes of information, check low byte, check high byte, `7E`; `7E` and `7D` inside the frame are stuffed as `7D 5E` and `7D 5D` [SPEC section 3]. The check is CRC-16/X-25, which gives `906E` over `123456789` [SPEC section 3]. The control byte selects connect, disconnect, accepted, refused, ready, not ready or an information frame and carries the receive number `R` and send number `S` modulo 8; the message carries its own length, with the read request `01 02 reg_hi reg_lo` and the answer `81 reg_hi reg_lo len_hi len_lo` plus the value [SPEC section 3]. The full control and message tables are in the statements ("The control byte" and "Messages"); they are not copied here.

## The two levels

Level 1, "frames and answers", teaches framing on a byte stream (R1), the association and refusal (R2, R3), request reassembly and one-frame answers (R4, R5), sequence numbers modulo 8 (R6), ignoring damaged, cut and foreign frames (R7), repeated requests (R14) and giving the connection up after silence (R15) [SPEC section 1]. Level 2, "the window", starts from the level 1 reference and teaches long answers cut at the announced maximum (R8), the announced window as a limit and a duty (R9, R10), not ready and resume (R11, R12), retransmission by timeout (R13), repeated requests (R14) and giving the connection up after silence (R15) [SPEC section 1; docs/REFERENCE.md]. R14 and R15 moved into level 1 because in the first round six of six passed them on the first judged run, without a hint. A stop-and-wait sender is legal in the style but rejected, because R10 asks the window to be used [SPEC section 5]. The level 1 reference adds 68 lines to `ml_frame.c` and 145 to `meterlink.c`; the level 2 reference adds 13 and 146 [docs/REFERENCE.md].

## The run

A plan is a list of steps drawn by `link.draw(level, seed)`: connect, read, noise, dup, disconnect and probe [SPEC section 2]. A step starts its drawn gap of 100 to 200 ms after the previous step is done (accepted connect or disconnect, refused probe, an answered and acknowledged read) or reaches its limit [SPEC section 2; link.py `draw`]. The end is fixed at 200 ms plus the sum of all gaps and limits, cut down to a whole 100 ms, plus three stamps; level 1 ends at 13.4 to 14.7 s and level 2 at 31.1 to 37.1 s [SPEC section 2, section 4; docs/lk13-prediction.md].

The reader holds its acknowledgement 40 to 60 ms after the first unacknowledged information frame and acknowledges in order only [SPEC section 2; link.py `ACK_DELAY`]. Faults of a read are `lose_i = k` (the k-th information frame is dropped, retransmissions count), `lose_ack = n`, `rnr = n` (not ready at the n-th acknowledgement, then ready 0.5 to 0.9 s later) and `mute` (at the first acknowledgement the reader sends nothing more in the step) [SPEC section 2; link.py `NOT_READY`]. A short silence of 1.0 to 1.4 s must be survived and a long one of 3.1 to 3.5 s ends the association [SPEC section 4; link.py `SHORT_QUIET`, `LONG_QUIET`].

Level 1 has three connections (the old two, then the new connect reuses the second's window and maximum), ten short reads, two requests in two frames, one damaged check, one foreign and one cut frame, two requests without a connection (after a disconnect and after a long silence), one repeated request, one short silence of 1.0 to 1.4 s and one long silence of 3.1 to 3.5 s [SPEC section 4; docs/SPEC-DELTA-lk13.md]. Level 2 has three connections (one window 4, one of 1 to 2, one of 2 to 4), eight short and five long reads (three of 600 to 900 bytes), one split request, the three noise frames, two lost information frames, one lost acknowledgement, two not-ready pauses, one repeated request, a request after a long silence, and a short and a long silence, the long one inside a long answer [SPEC section 4].

## Checks, limits and why

Weights and the rule each check judges are from SPEC section 5 and the statements. Timed limits are from SPEC section 3, where each limit sits between the nearest accepted design and the nearest rejected one; exact and count limits have no time tolerance because the property is byte or count exact.

| Check | Level | Weight | Limit | Why that limit |
|---|---|---:|---|---|
| `build` | 1, 2 | 1 | exact | the compiler decides; no ELF means no run [SPEC section 5] |
| `host-tests` | 1, 2 | 1 | exact | raw values of the pure functions; weight 1, in-process forgeable [SPEC section 5] |
| `trusted-inputs` | 1, 2 | 1 | exact | SHA-256 manifest of the harness files before and after the build [docs/TRUSTED.md] |
| `run-completes` | 1, 2 | 1 | plan end, 150 s and 280 s processor | completion lines, Renode's exit and the marker; processor budget, ten slices and pace-mark shares [SPEC section 5; docs/TRUSTED.md] |
| `framing` | 1, 2 | 3 | exact (R1) | every frame's flags, stuffing, check and address, with at least 5 frames judged [SPEC section 5] |
| `connect` | 1, 2 | 3 | 100 ms (R2, R3) | accepted `slow_15ms` answers 15 ms late (85% under), rejected 200 ms loop is 100% over, reference 16 us [SPEC section 3; link.py `V_ANSWER`, `REACT`] |
| `reads` | 1, 2 | 3 | 100 ms (R4) | same answer bound, at least 3 answered short reads [SPEC section 3, section 5] |
| `split` | 1, 2 | 3 | 100 ms (R5) | same answer bound, at least 1 split request [SPEC section 3, section 5] |
| `sequence` | 1, 2 | 3 | exact (R6) | `R` and `S` modulo 8 on every frame, at least 3 information frames [SPEC section 5] |
| `ignores` | 1, 2 | 3 | exact (R7) | 3 noise steps, each followed by an answered read [SPEC section 5] |
| `long` | 2 | 3 | 100 ms (R4, R8) | same answer bound, at least 3 long answers whole [SPEC section 3, section 5] |
| `frame-size` | 2 | 2 | exact (R8) | field length at most the announced maximum, the 16 not judged; at least 10 frames [SPEC section 3, section 5] |
| `window-limit` | 2 | 3 | count (R9) | at most `window` outstanding, at least 10 frames judged [SPEC section 5] |
| `window-used` | 2 | 3 | 25 ms (R10) | accepted `paced_5ms` fills in 15.0 ms (40% under), rejected wait-for-each-acknowledgement takes 40 ms at least (60% over), 10 ms a frame is 30 ms (20% over) [SPEC section 3; link.py `V_BURST`] |
| `not-ready` | 2 | 3 | exact (R11), 100 ms (R12) | no information after `not ready`; accepted `slow_15ms` resumes 15 ms late (85% under), rejected left to the 200 ms timer is 100% over [SPEC section 3; link.py `V_RESUME`] |
| `retransmit` | 2 | 3 | 150 to 350 ms, the repetition within 25 ms (R13) | accepted `t1_250ms` 250 ms (29% under 350), 200 ms is 33% over 150; rejected 50 ms and 600 ms; 100 ms by arithmetic 33% under and 500 ms 43% over; accepted `paced_all_5ms` repeats a window in 15.0 ms (40% under 25), one frame each 10 ms takes 30 ms (20% over, by arithmetic) [SPEC section 3; link.py `V_T1`, `V_AGAIN`] |
| `once` | 1/2 | 2 | exact (R14) | repeated request draws `ready` only, no new `READ`; answered read before the dup [SPEC section 5] |
| `idle-end` | 1/2 | 3 | 2 s (R15), silent by 2.8 s | 2 s is 43% over the longest drawn short silence of 1.4 s, rejected 0.5 s; accepted `idle_poll_100ms` gives up at 2.0 s (29% under 2.8 s), rejected never gives up [SPEC section 3; link.py `T_IDLE`, `V_SILENT`] |

A run needs every trusted line to count: missing `END`, a missing `STAMP` or a missing step line raises `link.Void`, and a frame the firmware owes and does not send is a FAIL [SPEC section 5; link.py `parse`]. A red `build` or `host-tests` ends the run before the simulation, so the rest are not run [level 1 statement; level 2 statement]. Completion needs the first `100000 STAMP`, `STAMP` every 100 ms, `END`, `ML_PEER_FINISHED` in `renode.log` and Renode's exit [docs/TRUSTED.md; trusted/tools/grade.py]. The processor budget is 150 s at level 1 and 280 s at level 2, the wall limit 600 s [trusted/tools/grade.py]; both budgets are three times the dearest accepted row of `lk19mx` (`never_sleeps`: 47.516 and 87.648 s on lk19mx, 47.45 and 92.245 s on lk20-mx), rounded up to the next 10 s [docs/lk20-prediction.md]. The run has ten whole-quanta slices and pace marks with the participant machine's instruction count; no `busy_limit` is passed because a poll is an accepted design (`ml_byte_get(&b, 0)`) and `reference/independent-l1/polled` sleeps 5 ms between looks. A reset restarts the firmware from flash keeping the RAM; the reader's `Reset()` is empty (`trusted/renode/ReaderPeer.cs:100`), so its plan, log and partial frame (`Rx`, lines 520-546) carry on and the run is judged. The accepted `never_sleeps` finishes; `never_sleeps_yield`, `reads_clock_always`, `loop_late` and `reset_loop_late` fail `run-completes` [docs/MEASUREMENTS.md; docs/lk20-prediction.md].

## What the twin cannot see

On this emulator a byte the firmware sends takes no time, so bit time and baud rate, the gap between bytes and the turn-around of a half-duplex optical head are not graded [SPEC section 1]. The limits are on simulated time between bytes the reader logged. Collisions, echo and noise below a byte are also not observable on the twin [SPEC section 9]. The register table answers any register at any time, an unnamed register answers four zero bytes, and no check reads such an answer [SPEC section 2].
