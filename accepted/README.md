# Accepted designs

Right firmware that differs from the reference where the statement leaves room. `trusted/twin/pack.py` puts them into the packs
of the levels where they apply, and `EXPECTED` has them as `pass`.

## `waits_after_the_last_frame`

A last consecutive frame that also fills its block leaves the waiting flag set; the sending loop asks `vg_isotp_tx_done()` before it
waits, so nobody waits. A persona of the round on vg09-l2 wrote it, and the host suite refused it until `485b5e7c`.
