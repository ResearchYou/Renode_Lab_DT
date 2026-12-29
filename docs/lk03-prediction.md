# lk03 prediction (MeterLink build step 1, second half), written before any pod

Written 29 Dec 2026 23:44 local, before the first lk03 pod. Prior facts: TurnKeeper measured
a model (reader) byte at 260 us, a reaction of 16 us from the last model byte to the
firmware's first byte, 5 us to hand over 21 bytes (SPEC section 9); a model register access
is dear in wall time (LEDGER 28 Dec 05:14: a polling loop over a C# register made 89 % of a
run and 16000 reads per word took 8.7 s of wall to 39 s); lk02 plain smoke cost 6.50 s wall
(L1 s1) and 13.73 s wall (L2 s1), peak 705 and 834 MB, processor 10.6 and 25.1 s.

## M1 - firmware burst in one ml_send (300 bytes, then 1000)

Prediction: every byte is logged in order, none lost. The virtual time first to last byte is
small: roughly 5 us / 21 bytes = 0.24 us/byte if the UART hand-over cost is per byte, so
about 70 us for 300 bytes (range 0..150 us) and about 240 us for 1000 bytes (range
0..500 us); if the Renode UART is instantaneous in virtual time both are 0..10 us. The
largest distance between neighbours is at most the 100 us global quantum (range 0..100 us),
most likely 0..2 us, except where a CPU/IRQ sync lands. Why: in lk02 a firmware answer
appeared 16 us after a reader byte and Renode's UART backend in this model handed 21 bytes
in 5 us.

## M2 - reader bytes during a long send (flood 1000 frames, bursts of four 64-byte frames)

Prediction: few or no frames lost: count 990..1000 of 1000, lost 0..10. Each burst is about
4 * (64 + 4 + 2 flags) = 280 bytes plus stuffing; if the send is instantaneous in virtual
time the reader emits at most one byte (260 us) during it; if it takes a UART byte time the
reader emits a few dozen bytes, well under the 512-byte message queue because the probe drains
between bursts. Any loss is therefore the UART's (bytes not captured while the ISR cannot
run / FIFO overrun), not the queue's, unless the probe stalls for >512 reader bytes.

## M3 - ml_reg_read of 900 bytes, 64 bytes, 4 bytes

Prediction: a model register access is expensive. 900 bytes is one write to 0x004, one read
of 0x008, and 225 word reads = 227 accesses. If one access is about 16 us (the TurnKeeper
reaction) the READ line to the first RX byte is about 3.6 ms; range 1..10 ms. With the CRC
over 900 bytes (ml_fcs: 7200 bit iterations in C at 168 MHz plus Renode emulation) add about
0.2..2 ms, so 4..12 ms total. For 64 bytes (2 + 16 = 18 accesses + CRC) predict 0.3..1.5 ms
without and 0.3..2 ms with the check; for 4 bytes (2 + 1 = 3 accesses) predict 0.05..0.5 ms
both ways. In all cases the 900-byte read stays far under 100000 us: prediction at least
88 % of the 100000 us margin left (no check => about 96..99 %; the model assumes 0 us).

## M4 - cost of a run

Prediction: plain smoke, 10 runs a level:
- L1 s1..10: wall 5.5..8.0 s (median about 6.5 s), processor 9..13 s, peak 680..760 MB.
- L2 s1..10: wall 12..17 s (median about 13.7 s), processor 22..30 s, peak 800..900 MB.
The probe that never sleeps (polling ml_byte_get(b, 0)) at L2 s1: per rule 6 about 25 wall
seconds per virtual second, so 31..37 s virtual gives 600..1000 s wall (prediction 700..900 s),
processor much larger (2 CPUs busy, 1200..1800 processor seconds), same peak memory
(800..900 MB). If it is faster, a polling loop without a model register access may keep the
CPU mostly in cheap instructions and be only 2..4 times the blocking run (40..100 s wall).

## M5 - no step at its limit

Prediction: over the 20 plain runs the largest ratio step time / plan limit is under 0.80,
most likely 0.45..0.70 on a read step that spends the drawn 0.5..0.9 s `ready` wait or a
long 900-byte answer plus retransmission (limits 4..6.5 s), or a `dup`/noise step at its
limit only if the design waits for the limit. No step is predicted to equal its limit.

## M6 - same binary across pods

Prediction: level 1 seed 1 and level 2 seed 1 plain smoke logs from two pods built from the
same staged tree are NOT byte-identical (lk02 saw 1 us timestamp and ordering differences in
462 lines across pods for different binaries; the emulator tick rounds time differently per
process). The frame sequence and check set should be the same. The first differing line is
expected to be an `RX` or `TX` line near the first firmware reaction, differing by 1..2 us
(and the pods may be on different nodes / kernels; the `NODE` line is recorded).