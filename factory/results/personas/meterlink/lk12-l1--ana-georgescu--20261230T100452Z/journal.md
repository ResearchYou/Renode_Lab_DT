# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, header, stubs, host tests, renode README.
Notes: HDLC-style framing, CRC-16/X-25 reflected (0x8408, init/ xorout 0xFFFF),
stuffing 7E/7D. Level 1: connect/disconnect->accepted, refuse info/RR without
association, reassemble split requests with RR acks, one-frame answers with
R=next expected reader frame, S=our info send count mod 8. Given examples E1-E5
confirm control encodings (RR = R<<5|1, info = R<<5|S<<1).
Realism notes for mentors later: no bit time/baud/turnaround modelled; pure poll
send with irq locked is not how I'd do it on real USART DMA/IRQ but fine here.
Plan: codec first, host tests via check, then protocol state machine.

## Block 1, before run 1 (~min 20)
Wrote ml_frame.c and meterlink.c. check: host examples all 3 pass.
Typing 154 lines this block (over pace, block will cost ~40 min; noted to keep
next block smaller). Expect: connect/reads/split/sequence/framing/ignores green,
maybe reveal reassembly or R/S edge cases.

## Block 1, after run 1 (~min 40)
Result: 22/22, all 10 checks green on first run. Host suite 443/443 in grader.
Took no hints, one twin run. Session time cost ~40 min because I typed 154 lines
in one block (almost 2x pace); next time I would split codec and protocol across
two blocks or keep the first draft leaner.
Mentor notes / realism: the framing and CRC rules are standard and examples are
enough; students will trip on LSB-first CRC and on 7D-ending-at-flag aborts.
The twin has zero send latency and no bit-time/baud, so a half-duplex optical
head turn-around and collision behaviour are invisible; also no retransmission
timer on loss is tested at level 1 even though the statement mentions lost frames.
The starter stub and ml_io.c are clean; ml_send locking IRQs around uart_poll_out
is a bit blocking for real Zephyr (usually irq-driven TX or DMA), but acceptable
for a small teaching port. What mentors must explain: R vs S bit positions,
cumulative ack, that connect resets sequence numbers, and cut-frame recovery on
the next flag.
BLOCK DONE

