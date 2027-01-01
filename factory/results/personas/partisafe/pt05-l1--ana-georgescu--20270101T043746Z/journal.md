# Journal of Ana Georgescu

## Block 1 (~min 0-10)
Read problem.md and the given firmware once. Level 1 is a Zephyr userspace/MPU exercise; I know this API from nRF Connect SDK work. Plan: fill ps_pure.c first, then supervisor.c with a scratch(256 B)/stack(1024 B)/z_libc_partition domain, one unprivileged thread per job on ps_plugin_stack, sem granted, ps_on_fault only records state (no waits). Watch out: scratch partition must be 256 B so ps_neighbour at +256 stays outside; the 512 alignment is just placement.
Feeling: confidence 4/5. Realism note for later: Zephyr 4.4 k_mem_domain_init pointer-array signature differs from older west tutorials.

## Block 1, run 1 (~min 29)
Did: implemented ps_pure.c and supervisor.c (domain with scratch 256 B, stack 1024 B, z_libc_partition; semaphore grant; one K_USER thread per job at prio 5; ps_on_fault stores reason/addr/thread only; supervisor polls and answers).
Expect: host tests and basic wall/report checks green; maybe a partition alignment surprise on real MPU.
Result: run-twin 25/25, all 12 checks PASS. 29/29 host cases green.
Feeling: confidence 5/5, satisfaction 5/5. Fast and clean, no twin weirdness at level 1.
Mentor notes: (1) k_mem_domain_init takes an array of partition pointers in 4.4, easy to get wrong from older examples; (2) scratch partition must be 256 not 512 despite 512 alignment, otherwise ps_neighbour is inside the wall; (3) stack partition must use the whole 1024-byte object, not Zephyr's reported usable stack; (4) ps_on_fault must not block: record and let the supervisor answer; (5) the 1 ms settle after the semaphore protects against a post-give write (TOCTOU-style) without hurting R1; (6) note for students: the twin did not complain about anything at level 1; real Cortex-M4 MPU would ignore misaligned regions, so partition alignment matters.
Next: none, level 1 passed.

BLOCK DONE

