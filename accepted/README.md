# Accepted designs

Right firmware that differs from the reference where the statement leaves room. `trusted/twin/pack.py` puts them into the packs
of the levels where they apply, and `EXPECTED` has them as `pass`.

## `waits_after_the_last_frame`

A last consecutive frame that also fills its block leaves the waiting flag set; the sending loop asks `vg_isotp_tx_done()` before it
waits, so nobody waits. A persona of the round on vg09-l2 wrote it, and the host suite refused it until `485b5e7c`.

## `cluster_every_46_ms`

Sends `0x300` every 46 ms; rule 2 allows 50 ms +- 5 ms. `no-flood` counted at most 618 frames in a shift, a cycle of 48.5 ms, and refused
this one with 652 (au04, `vg10-l3`, seeds 1 and 2; wrong up to `vg11`). It counts from the 45 ms of the rule now: 668. Cycles of exactly 45 or 55 ms are
no accepted designs: the gateway's timer leaves up to 0.1 ms between two frames beyond the nominal value, and `cluster-period` fails on it, as rule 2 says.
