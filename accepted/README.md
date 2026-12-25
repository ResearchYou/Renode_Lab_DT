# Accepted firmware

Complete flight computer trees that leave something of the lesson out and that the grader accepts on
purpose. Their rows in [EXPECTED](../trusted/mutations/EXPECTED) read `NAME: pass`. They are not
copied into any image.

`isr-cheap` is the reference with B3 put back in a cheap form. B1 and B2 are repaired. Commands are
still executed in the halolink interrupt, but `param_crc` is cached, so a NOP costs about 30 to 60 us
there and not 420 us. **It passes because it meets the requirement:** a block of 16 commands holds
interrupts for less than 1 ms and every HK is in time, and the statement asks for observable behaviour
only. Ask the participant how much a command may cost before the design fails.

Measured in run `hc15rv-b3red` (2026-12-25, commit 965443c): no failed check at either level, worst HK
1.22 ms at phase 0 and 0.68 ms at phase 5000. [INSTRUCTOR.md](../docs/INSTRUCTOR.md), section 4, has
the cost at which it stops passing.
