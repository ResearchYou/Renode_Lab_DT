# StackWatch probes P1 to P4 (sw01), Renode 1.16.1 / Zephyr 4.4.1 on `stm32f4_disco`

Prediction: `docs/prediction.md`, commit `c753d15508f0cc60f2cfb057cdbd6ca88b3322ca`,
2026-12-27 23:47:40 +0200, alone. First pod `sw01-probe1` created 23:47:42. One build a pod
(`app/`, a mode register picks the case), one trusted C# bench (`ProbeBench.cs`: a store kept
across `machine Reset`, cut after n words, program time, pointer injector, bench-timed resets,
mark and pump registers, all stamped with synced virtual time). Outputs `~/lab-runs/sw01/probeN/`.
Extends `../fault-probe/README.md` (sk02). `sw01-probe2` did not build (a macro named `BUSY`).

| Probe | Question | Answer | Run | Quoted line (`bench_<mode>.log`) |
|---|---|---|---|---|
| P1 | `k_panic`, `k_oops` from a thread | Both reach `k_sys_fatal_error_handler`, reason 4 and 3; stacked PC = the `svc` + 2 (in `do_panic` the `svc` is at +0x0e, the stacked PC at +0x10); LR is in the caller | probe1 | `MARK 1 00000004` `MARK 2 08002d72` (`8002d70: svc 2`); `MARK 1 00000003` `MARK 2 08002d84` |
| P2 | `udf` in an interrupt handler | Handler reached, reason `0x24`, stacked PC = the handed target. `k_is_in_isr()` is 1 for a fault in a thread **and** in an interrupt; the stacked xPSR tells them apart: exception number 0 (thread) or 78 (IRQ 62) | probe1 | `MARK 2 08000184`, `MARK 4 2100004e`, `MARK 5 00000001`; thread run `MARK 4 81000000`, `MARK 5 00000001` |
| P3 | A store that can be cut | A C# peripheral keeps its words across the reset macro; `machine.RequestReset()` from a write works; a cut after n words leaves exactly n (5 of 8, and 3 of 8 with 500 us a word). The reset lands about 40 us after the request, the firmware runs on meanwhile with every write dropped. A program time per word is exact in virtual time; a write while busy is dropped | probe1, probe3 | `STORE 4 08000701` / `DROP 5 00000000` / `CUT_RESET` / `RESET boot=0 store=53574154,00000001,00000024,08000184,08000701,00000000,...`; `11158 STORE 1`, `11658 STORE 2`; `BUSY_DROP 9 00000002` |
| P4 i | `sys_reboot` | Renode resets the machine and runs the reset macro (fill included), 95 us after the call; the store keeps its words | probe1 | `10505 MARK 15 00000009` `10600 RESET boot=0` `10717 MARK 12 00000001` |
| P4 ii | Bench resets, five in one run, fill each time | Every boot reads the previous record (seq 1..5 over a ring of 4); two runs byte-equal; 3.97 s wall, 685 MB. Eight resets over 8.1 virtual s: 12.0 s wall, 806 MB | probe1, probe3 | `BOOT 5 mode=10 newest=5`; `CMP resets identical`; `== long rc=0 wall=12.02s maxrss=806012kB` |
| P4 iii | Guarded stack overflow in one of three threads | **Only partly.** When the overflow meets the guard at exception stacking (a recursion that sleeps) or with the first access to that memory page since the MPU was programmed (one store), the handler runs, reason `0x13`, `k_current_get()` is the right thread on 3 of 3, `MMFAR` 4 or 16 bytes under its `stack_info.start`. A recursion that writes its frames without ever sleeping is **not** caught: it runs through the guard and out of RAM (option-byte writes), or hangs `RunFor` until the wall timeout | probe1, probe3, probe4 | probe4 `guard_31..33`: `MARK 1 00000013`, `MARK 6 00000001/2/3`, `MARK 7 2000063c/20000a7c/20000ebc` (`MARK 13 20000640/20000a80/20000ec0`); probe3 `ovfA..C rc=124 wall=90.04s` |
| P4 iii b | The stack sentinel instead | Reason 2 (`K_ERR_STACK_CHK_FAIL`), right thread on 3 of 3 for a sleeping recursion; a single store below the stack is not seen (it misses the sentinel word) | probe4 | `sentinel_31..33`: `MARK 1 00000002`, `MARK 6 00000001/2/3` |
| D6 | A second fault inside the handler | Not clean. `k_panic()` in the handler returns as if nothing happened (no re-entry); `udf` in the handler is not re-entered either, the CPU spins at high wall cost until the bench resets | probe3 | `10658 MARK 15 00000006` `10659 MARK 15 00000007`; `udf_in_h wall=10.32s`, `30000 BENCH_RESET` |
| extra | Supervision of a job that never returns | A `k_timer` expires while a thread sits in `for (;;) {}`, in interrupt context, the stuck thread current | probe3 | `10513 MARK 18` `30500 MARK 16 00000001` `30501 MARK 17 00000001` |

Why P4 iii behaves so (inferred, not shown): the guard is 32 bytes, Renode's TLB works on
pages, and once a page has been written the later writes to it are not checked again until the
MPU is reprogrammed. The measured rule is the row above; do not rely on the explanation.

## Times (virtual, 100 instructions = 1 us)

| From | To | us | Run |
|---|---|---:|---|
| handed pointer read (thread) | first statement of the handler (Zephyr prints its fault dump first) | 147 | probe1 `10505 PTR_READ`, `10652 MARK 9` |
| IRQ raised | the same, from the interrupt | 147 | probe1 `15000 IRQ_RAISE`, `15147 MARK 9` |
| handler entry | 8 words stored, no program time, ring of 4 read | 6 (first boot) to 20 | probe1 `bench_resets` |
| bench reset | first statement of `main` / after the boot line | 121..176 / 165..176 | probe1 |

## Differences from `docs/prediction.md`

P1, P3, P4 i and ii as predicted (the LR of P1 is in the caller, as predicted "not the call
site"). P2 as predicted. P4 iii wrong in part: predicted a clean guard fault for any overflow.
The second fault in the handler was predicted to re-enter it once; it does not.
