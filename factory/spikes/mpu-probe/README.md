# MPU probe: memory protection between two threads (C14), Renode 1.16.1, Zephyr 4.4.1, stm32f4_disco

Verdict: **GO** (rules for the spec at the end). Workers mu01 and mu02.

## mu01's reading was wrong

mu01 reported "every user thread faults before user code: NO-GO". The fault address
0x20000800 was taken to be `mempool`, the plugin's partition. It is not: `mempool` was at
0x20001000 in that build, and 0x20000800 is `z_arm_tls_ptr`, Zephyr's TLS pointer, inside the
C library partition `z_libc_partition`. So no allowed write was ever refused. The cause was
our set-up, not Renode.

## Reproduce

`run.sh` builds three variants and flies every case twice in one pod (about 4.5 minutes).

```bash
D=$(mktemp -d); mkdir $D/p; cp -r app MpuBench.cs run.sh $D/p/; cd $D
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware . --firmware-path /work \
    --cpu 1 --mem 3Gi --id <tag> --out ~/lab-runs/<tag> --collect /workspace/output \
    --cmd 'cd /work && bash p/run.sh'
python3 table.py ~/lab-runs/<tag>/output/output/bench_tables_a.log
```

Runs: `mu02-p1` (Q0: mu01's application with return codes and MPU dump, two Zephyr samples),
`mu02-p3` (all answers below). `mu02-p2` had two faults of the probe (see "Probe errors").
Calibration in `p3`: `25903 MARK 1 00000013`. All 7 bench-log pairs `identical` (the calibration flew once).

## Q0: why was the "allowed write" refused?

| what | result (`mu02-p1`) |
|---|---|
| `samples/userspace/hello_world_user`, twice | `Hello World from UserSpace! (stm32f4_disco/stm32f407xx)`, UART logs equal |
| `samples/userspace/prod_consumer`, twice | data flows (`processing payload #8 complete`), UART logs equal; run a hit the 60 s host timeout |
| mu01's application | `k_mem_domain_init`, `add_partition`, `add_thread` all return 0; fault `MMFAR 0x20000800` |

The dump at the fault (`uart_Q1_a.log`), with `mempool=20001000`:

```
MPU R1 RBAR=20000001 RASR=110b0021     all 128 KiB SRAM, privileged only: decides 0x20000800
MPU R2 RBAR=20001002 RASR=130b0009     our 32-byte partition at 0x20001000
MPU R3 RBAR=20008403 RASR=130b0013     user stack, 1 KiB
MPU R4 RBAR=2000b504 RASR=150b000b     stack guard;  R5 to R7 off
```

`addr2line`: pc `__aeabi_read_tp` (`__aeabi_read_tp.S:25`), lr `z_thread_entry`
(`thread_entry.c:51`). Every user thread reads `z_arm_tls_ptr` there before its entry function.
A private memory domain must therefore hold `z_libc_partition` (the samples' domains do).
Repaired (`mu02-p3`), the dump shows `MPU R2 RBAR=20000802 RASR=130b000b` (0x20000800, 64
bytes, user read/write) and the allowed write is seen: `w0=600d0000`.

## Q1: a user thread that works

`Q1 take=0 join=0 w0=600d0000 w1=00006001 w2=00006002 faults=0`: a write before the system
calls, `k_sleep` (returned 0), `k_sem_give` on a granted semaphore, a write after them.

## Q2: one forbidden access each

All caught with reason `0x13` (data access violation), MMFAR equal to the target, the thread
named `plugin`, the target unchanged when the supervisor reads it back.

| case | target | result (before, after) |
|---|---|---|
| a write supervisor word, far page | 0x20004000 | caught, 5a5a5a5a, 5a5a5a5a |
| b read of it | 0x20004000 | caught, unchanged; the partition received 00000000 (nothing leaked) |
| c write 256 bytes after a 256-byte partition's start | 0x20001100 | caught, 5a5a5a5a, 5a5a5a5a |
| d GPIOD ODR | 0x40020C14 | caught, 0, 0 |
| e flash | 0x080E0000 | caught, 0, 0 |
| f 4 bytes under the stack region (stack object - 4) | 0x20007BFC | caught, 0, 0 |
| f' 4 bytes under `stack_info.start` as read before the thread started | 0x20007C3C | **not refused**: deadbeef written |

f' is not a miss of the twin: that word is inside the thread's own 1 KiB user region. With
`CONFIG_MPU_STACK_GUARD`, `stack_info.start` is 64 bytes higher before the thread drops to user
mode and moves down to the region base when it does (`arch_user_mode_enter`,
`arch/arm/core/cortex_m/thread.c`). mu01's case used the same wrong address.

## Q3: the table, CONFIG_USERSPACE

Columns: allowed writes first, and who wrote the forbidden word just before: nobody, a supervisor
thread (context switch), or a timer ISR (no MPU reprogramming). `5A` / `77`: the word after the
case is the supervisor's 5a5a5a5a / 77777777; the plugin's deadbeef never appears.

| N | past end | 1, none | 1, thread | 1, ISR | 1000, none | 1000, thread | 1000, ISR |
|---|---|---|---|---|---|---|---|
| 32 | 0 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 32 | 32 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 32 | 64 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 32 | 256 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 32 | 1024 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 256 | 0 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 256 | 32 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 256 | 64 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 256 | 256 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 256 | 1024 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 1024 | 0 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 1024 | 32 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 1024 | 64 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 1024 | 256 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 1024 | 1024 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |

90 of 90 caught (`bench_tables_a.log`, ids 100 to 189).

## Q4: containment

100 plugin starts, one every ~100 ms, each does an allowed write and then the forbidden one;
a supervisor thread pulses every 10 ms. `Q4 ran=100 caught=100`, `longest_gap_us=10503`
(954 pulses). The 100th start ran (`MARK 31 d00d0064`) and the far word was still
`11111111` (`MARK 32`).

## Q5: the MPU by hand, no CONFIG_USERSPACE

Region layout that works (`mpu_setup` in `app/src/main.c`), higher number wins: 0 flash
read/execute, **1 all SRAM privileged**, 2 bench, 3 peripherals, **4 plugin stack user**,
**5 plugin data user**; `CTRL = ENABLE | PRIVDEFENA`, DSB, ISB. The thread then sets
`CONTROL.nPRIV`. Three things a student also needs: without userspace nPRIV is not saved per
thread, so the fault handler must clear it before another thread runs; after dropping privilege
the thread can read no supervisor variable; and a thread cannot simply return.

Q2 a, b, c: caught (MMFAR 0x20003400, 0x20003400, 0x20000500). Here "thread" means the
supervisor wrote after the MPU was set and before the plugin started.

| N | past end | 1, none | 1, thread | 1, ISR | 1000, none | 1000, thread | 1000, ISR |
|---|---|---|---|---|---|---|---|
| 32 | 0 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 32 | 32 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 32 | 64 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 32 | 256 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 32 | 1024 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 256 | 0 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 256 | 32 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 256 | 64 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 256 | 256 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 256 | 1024 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 1024 | 0 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 1024 | 32 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 1024 | 64 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 1024 | 256 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |
| 1024 | 1024 | caught 5A | caught 77 | caught 77 | caught 5A | caught 77 | caught 77 |

90 of 90 caught (`bench_Q5_a.log`).

| wrong version | twin (`mu02-p3`) | silicon |
|---|---|---|
| (i) SRAM region numbered above the user's (6) | first allowed write refused, `MMFAR 20000400` (the partition), in both cases; the forbidden write is never reached | from the manual: the same, the higher region number decides |
| (ii) data base not aligned (mempool+512, size 1024) | the region is ignored (1.16.1 `get_phys_addr_mpu`, `if(base & mask) continue`): first allowed write refused, `MMFAR 20000600` | from the manual: ADDR is only bits [31:N], N = log2(size), so the low bits cannot move the base; software must align it. A region starting at mempool is the expected result, **not** the twin's. Not verified on silicon |
| (iii) no DSB/ISB after CTRL (nor ISB after CONTROL) | no difference: MMFAR = the targets, both caught | from the manual: DSB then ISB, or an exception entry/return, is needed before the new setting is guaranteed; here the switch into the plugin thread is such a return |

The "from the manual" cells rest on the ARMv7-M rules as repeated by vendor documents
([MPU_RBAR ADDR field](https://onlinedocs.microchip.com/oxy/GUID-199548F4-607C-436B-80C7-E4F280C1CAD2-en-US-1/GUID-DE3C5475-3F77-4733-8803-A606C99A5034.html),
[updating a region](https://onlinedocs.microchip.com/oxy/GUID-199548F4-607C-436B-80C7-E4F280C1CAD2-en-US-1/GUID-F8A7DB92-5109-4384-ACB4-4D0CD11B8EDF.html));
the Architecture Reference Manual's own text was not read.

## Q6: cost

10 virtual seconds of Q4: wall 16.49 s and 17.67 s, processor (user+sys) 16.44 s and 17.39 s,
peak Renode memory 757 MB and 750 MB. Whole pod: 265 s wall, 974 MB peak, 1 CPU.

## Verdict and rules for the spec

**GO.** Q1 works, every Q2 and Q3 access that is forbidden by the MPU is caught, Q4's longest
gap is 10.5 ms (limit 20 ms).

The one miss known for 1.16.1 (stackwatch-probe P4 iii, not flown here) is a small *forbidding*
region inside a 1 KiB page that a larger permitting region has already opened. Rule to keep it
out of a scenario: **grant only, never carve.** The background for user code is privileged-only;
every user region only permits; no no-access or read-only region (nor a disabled sub-region used
as a guard) is placed inside a user-permitted one.

A grader may judge on this twin: whether a forbidden access faults; reason 0x13 and MMFAR; which
thread; that the target is unchanged and nothing was read; that the system goes on and the plugin
can be restarted; that allowed accesses and system calls work; wrong region numbering.

A grader must not judge: guards or holes inside a permitted region; missing DSB/ISB; what a
misaligned region does (the twin ignores it); CFSR read in the fatal
handler (it read 0 in mu01 and mu02); cycle or latency costs of the MPU.

The statement must say: the twin does not model barriers or pipeline effects of MPU updates; it
may miss a region that forbids inside a page another region permits; a misaligned region is
ignored by the twin but not by silicon (from the manual); silicon is the reference.

Not tested here: unaligned accesses across a region end, sub-region disable, DMA, FPU stacking,
the privileged stack, a hostile plugin's system-call arguments.

Also for the statement or starter: a user thread's memory domain needs `z_libc_partition`; the
stack boundary is the MPU region (the whole stack object), not `stack_info.start` before start.
`z_libc_partition` is user-writable and holds the TLS pointer, so a trusted handler had better
not rely on TLS-based `k_current_get()` against hostile code (from the layout; not tested).

## Probe errors found on the way (`mu02-p2`)

Q5 read the supervisor variable `variant` after dropping privilege, so every manual case
faulted at its address (`MMFAR 20004888` = `.bss.variant`); the Q2 f address was the one of f'.
Both are fixed in this tree; `p2`'s userspace results agree with `p3`'s.
