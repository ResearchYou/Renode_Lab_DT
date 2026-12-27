# tc10: prediction, written before any other change (27 Dec, about 18:25)

1. **D2 on the flown logs** (~/lab-runs/tc08, ~/lab-runs/tc09/c-rows-l*): the only verdict that moves is `mode-return`
   of the level 2 untouched starter (seeds 1 and 2), pass -> fail. Nothing of a reference or an accepted alternative.
2. **Smallest margin per level** on seeds 1..10 and 50001..50010: completion over deadline at all three; L1 about 33 %
   (31..40), L2 about 34 % (31..40), L3 about 36 % (30..42). No quantity under 25 %.
3. **`busy_wait`** ends on the processor budget: a firmware that only spins costs Renode far more than a processor
   second per virtual second, so `run-completes` fails on processor time after about 20 s (L1, L2) and 40 s (L3) of
   the first seed, evaluation wall 45 to 75 s with the build; the second seed is not flown.
4. **Matrix**: of the 58 mutants I expect 4 to differ from the host model's row on the twin (in any check, mostly
   collateral in `sometimes`/`always`); named check missing at a seed: 1. Trusted least:
   `created_in_the_interrupt_handler` (the model assumes a kernel assertion; `prj.conf` has no `CONFIG_ASSERT`),
   `switch_hooks_without_the_extra_tick` and `ticks_without_the_extra_one` (their cut distributions in the model come
   from two-job probes, not from four-job runs).
