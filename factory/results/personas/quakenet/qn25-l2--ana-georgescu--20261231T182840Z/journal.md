# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md and level1/problem.md completely, then skimmed the starter. Core level 1 is already filled in here, so this is the three level-2 changes: parser resync, detector confirmation length, PICK peak + Pd + AMP.
Notes for mentors: frame payload can contain 0x7E, so the rx parser must not trust the first length byte and must not wait on a bogus candidate that claimed more bytes than are left before a real beacon. I'll use a small sliding raw-byte buffer and validate a complete CRC-ok beacon ending on the current byte.
Detector: specified confirmation is 140 samples at/above 4.0; pick index stays first crossing - 25. Fine, rejects 0.5 s bursts and accepts the promised 1.86 s hold.
Pd: two 0.8 Hz second-order high-passes plus plain double integration; scale mg -> um/s^2 (9806.65), dt=0.01 s. Keep a history ring so qn_pd_um can be asked later.
AMP: wait until >3 s of Pd samples are in, then queue for own slot, never repeat. PICK peak computed from detector history at confirmation.
Expect: implement, run `check`, iterate; no hints needed unless hardware/twin looks fake.

## Block 1, check 1 (~min 38, typing over pace)
Doing: implemented all three parts (parser sliding buffer validating any beacon ending on the current byte; detector confirmation 140 samples, history ring for peak; Pd with two 0.8 Hz HP + plain double integration; AMP queued at pick+310 samples; PICK peak field filled; rx_byte uses qn_rx_feed).
Result: `check` compiles clean with -Wall -Wextra -Werror and 135 checks, 0 failed, ALL PASS. Pd tests all pass within factor 1.5.
Feeling: confidence 4/5, frustration 1/5. Typing pace was too fast (151 lines) so the block charged 37.8 min; next blocks slower.
Realism notes: none in host suite. On real nRF52 I'd double-check ISR buffer bounds; the RX parser is in the radio IRQ and does a 24-byte scan per byte, cheap enough, no allocation, bounded arrays. The dumb hall sensor/gravity high-pass is physical.
Next block: run the twin network run to check beat/pick/AMP/parser faults and audit behaviour.

BLOCK DONE

## Block 2, run 1 (~min 38+2)
Doing: ran the twin unchanged after the host suite passed.
Result: PASS, 28/28, all checks green. Detector bench 8 traces / 6 picks; picks S1 -18.9ms S2 -54.5ms S4 +22.6ms S5 +33.3ms S6 -52.6ms; peaks exact; Pd ratios 141/148, 377/355, 56/56, 243/213, 182/142 um; AMP sent 3.21..3.51 s after pick; no pick from the knock; S1 beacon resync behind junk worked; S4 collision retransmitted.
Feeling: confidence 5/5, frustration 1/5. Solved in one network run, no hints.
Mentor notes: students will mostly trip on (a) parser resync: a bogus length must not block a later 0x7E, and 0x7E inside payload, (b) detector confirmation length between 0.5 s and 1.86 s (140 samples), (c) Pd filter: 0.075 Hz lets two integrations blow up noise; two 0.8 Hz high-passes fix it, (d) AMP must not be sent before 3 s are over and only once. Realism: the synthetic Pd values are plausible; the station clocks/timing look believable; QnAccel FIFO burst IRQ is a bit unusual vs a real FIFO watermark IRQ but behaves consistently. Station-audit not run in everyday twin but same detector passed the bench.

BLOCK DONE

