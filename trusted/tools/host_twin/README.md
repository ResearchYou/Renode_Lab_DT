# Host twin

`twin.sh <firmware_dir> [phase_us] [out_dir]` compiles a BMU tree natively (its real `main.c`,
`link.c`, `pdu.c`, `bms.c`, `chain.c`, `proto.c`) against `twin.c`, a frame-level model of n1..n5 that
uses the trusted `pack_model.c`, `chain_frame.c`, `stimulus.c` and `faults.h` (`TWIN_SEED=<n>` gives the stimulus of that seed), writes `n0.log`..`n5.log` in the
nodes' own format and judges them with `check_bms.py`. One run takes about 3 s.

It predicts what a scenario run will say, so a mutant or a rule can be tried before cluster time is
spent. **It is never evidence**: a verdict counts only from a run of the image. It is not shipped in
the image.

- `TWIN_PATCH=<file>`: apply a patch to a copy of the tree first.
- `-D__arm__=1` is set, so a branch meant only for the target is the one that runs;
  `TWIN_DEFINES=" "` compiles the branch the host suite sees.
- `TWIN_CPPFLAGS=-DTWIN_NO_F10`: the stimulus of the images up to bms11.

Not modelled: interrupts and thread preemption, CPU time, UART overruns, Zephyr configuration,
the PDU's bus voltage in the first milliseconds of a precharge.

## Calibration (25 Dec 2026)

- Reference at phase 0 with the old stimulus: 15 of 15, as `bms11/p0`; event times agree within
  12 ms.
- The 16 patches of `trusted/mutations` with the old stimulus and the bms11 validator: the failed
  set equals `EXPECTED` for 11. The rest differ in checks that sat within 0.1 s or 0.5 % of their
  limit (`limits_slow` charge-taper, `soc_no_ocv` soc-accuracy) or that sampled every 100 ms
  (`open_under_load`); two (`no_taper`, `precharge_no_timeout`) differ only with F10.
- So: a predicted failure far from its limit is reliable, a predicted pass near a limit is not.
