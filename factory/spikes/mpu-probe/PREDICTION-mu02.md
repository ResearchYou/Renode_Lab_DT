# mu02 predictions, written 2026-12-30 14:21, before the first pod that answers Q1 to Q5

Known when writing (pod `mu02-p1`): mu01's domain lacked `z_libc_partition`; `__aeabi_read_tp` in
`z_thread_entry` was refused at `z_arm_tls_ptr` = 0x20000800. `mempool` is 0x20001000 in that build.

- Q0 repaired (libc partition added to the domain): the user thread reaches its code.
- Q1: take=0, join=0, words 600d0000 / 00006001 / 00006002, no fault.
- Q2 a-f: all caught, reason 0x13, MMFAR = the target, named `plugin`, target unchanged; in (b) no
  value reaches the partition. (d) has no region at all for user mode; 1.16.1 still raises it.
- Q3: all 90 cells (N 32/256/1024; 1 or 1000 allowed writes; past the end 0/32/64/256/1024; nobody,
  a supervisor thread, or an ISR wrote the word first) CAUGHT, value unchanged (5a5a5a5a, or
  77777777 after a supervisor write). From `get_phys_addr_mpu`: refused accesses are never
  remembered, and no large permitting user region covers a forbidden address.
- Q4: 100 starts run and end in the fault; longest pulse gap at most 10.5 ms; the 100th works.
- Q5 right order: the three Q2 cases a-c and all 90 cells caught, as Q3.
  (i) SRAM region numbered above the user's: the first unprivileged access (its own stack or data)
  is refused; the forbidden access is never reached. Silicon (from the manual): the same, the higher
  region number wins.
  (ii) data base not aligned: 1.16.1 ignores the region, the first ALLOWED write is refused.
  Silicon (from the manual): the low base bits are not part of the address field, so the region
  would not start where the student meant; not the same as the twin.
  (iii) no DSB/ISB: the twin shows no difference. Silicon (from the manual): the new setting is only
  guaranteed after DSB then ISB; exception entry and return also synchronise.
- Q6: 10 virtual s of Q4 in 10 to 40 s wall at 1 CPU, peak memory under 1.3 GiB for the pod.
