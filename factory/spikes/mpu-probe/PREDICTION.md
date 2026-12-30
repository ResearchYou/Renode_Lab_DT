# Predictions before the first pod (mu01, MPU/userspace probe)

Written from `../stackwatch-probe/README.md` (sw01, P4 iii), `../fault-probe/README.md`
(sk02), `../driver-probe/README.md` and Zephyr 4.4.1 `cortex_m_fault.c` / `fatal.h`
(as dumped by `sk02-inspect`). Renode's MPU permission cache is assumed to work on 1 KiB
pages and to be cleared whenever the MPU is reprogrammed (Zephyr does this on a thread
switch with `CONFIG_USERSPACE=y`).

- **Calibration.** Rebuilding stackwatch-probe's guarded overflow (`guard_31`: thread 0
  of 3 recursing with `k_msleep(1)` under `CONFIG_MPU_STACK_GUARD`) gives
  `MARK 1 00000013`.
- **Q1.** A `CONFIG_USERSPACE=y` application builds for `stm32f4_disco`, boots in Renode
  and runs a `K_USER` thread in its own `k_mem_domain` partition. `k_sleep(K_MSEC(5))`
  and `k_sem_give()` on a granted semaphore both return 0 and main's `k_sem_take()`
  succeeds. Prediction: flash about 35 KiB, RAM about 14 KiB (compared with the build
  output).
- **Q2.** All six single forbidden accesses are caught on first touch (the MPU is
  programmed before the user thread starts and the target page has not been touched by
  it): handler reached, Zephyr reason `0x13` (`K_ERR_ARM_MEM_DATA_ACCESS`); `CFSR` read
  in `k_sys_fatal_error_handler` is 0 because Zephyr clears MMFSR first (the serial
  dump shows DACCVIOL / MMFAR); `MMFAR` equals the target address; `k_current_get()` is
  the plugin thread; the target word is unchanged. (d) GPIOD ODR `0x40020C14` unchanged;
  (e) flash `0x080E0000` still `0xFFFFFFFF`; (f) `MMFAR = stack_info.start - 4`.
  Prediction: (a),(b),(c),(d),(e) caught; (f) caught (reason `0x13`, or `2` if Zephyr's
  stack-fail check rewrites the reason).
- **Q3, no preemption** (1 KiB page): missed when the forbidden address lies in the same
  1 KiB page as the partition (already cached allowed by the allowed writes), caught
  when it lies in another page. Same for 1 and 1000 allowed writes:

  | partition | delta 32 | delta 64 | delta 256 | delta 1024 |
  |---|---:|---:|---:|---:|
  | 32 | MISSED | MISSED | MISSED | CAUGHT |
  | 256 | MISSED | MISSED | MISSED | CAUGHT |
  | 1024 | CAUGHT | CAUGHT | CAUGHT | CAUGHT |

  Value: if caught, unchanged (`0x5A5A5A5A`); if missed, `0xDEADBEEF`.
- **Q3, supervisor pre-write (1 ms timer), `CONFIG_USERSPACE=y`.** The switch to the
  privileged supervisor thread reprograms the MPU and clears the cache, so the target
  access after the switch is a first touch: predicted CAUGHT for every combination, word
  stays `0x77777777` (supervisor wrote it). If a context switch does not clear the cache,
  the no-preemption table applies instead; value then `0xDEADBEEF` when missed.
- **Q4.** Handler returns, Zephyr aborts the faulting user thread, supervisor recreates
  it: 10 plug-in starts/faults in 2 s, 10 generations logged, 10th start works, no stack
  or object leak; pulse every 10 ms, longest gap predicted 10.0-11.0 ms (one fault
  handler without serial dump).
- **Q5.** Manual MPU (`CONFIG_USERSPACE=n`, MPU->RNR/RBAR/RASR/CTRL with PRIVDEFENA,
  CONTROL.nPRIV=1) gives the same catches as Q2 (a),(c) and Q3 1 KiB: (a),(c) caught;
  1 KiB no-preemption table same as above; with a supervisor pre-write the target page
  may stay cached across the switch (no MPU rewrite), predicted MISSED for all deltas if
  privilege is not part of the cached permission, otherwise same as no-preemption.
- **Q6.** 10 virtual seconds of Q4: Renode wall about 14-16 s, consecutive pulses,
  process CPU about 15 s, peak memory about 800-900 MiB (pod peak including build about
  950-1050 MiB).
- **Q3 DECIDING PREDICTION:** a forbidden write is caught when the target page has not
  been accessed since the MPU was programmed, and missed when the target page was already
  accessed (allowed) since the MPU was programmed.