# Predictions before the first pod (sw01, StackWatch probes P1 to P4)

Written from `../../fault-probe/README.md` (sk02) and knowledge of Zephyr 4.4 on Cortex-M4.

- **P1.** `k_panic()` and `k_oops()` from a thread both reach `k_sys_fatal_error_handler`
  (both are an `svc`): reason 4 (kernel panic) and 3 (kernel oops). The stacked PC is the
  instruction after the `svc`, so call site + 2; LR is not the call site in general.
- **P2.** An `udf` in an interrupt handler reaches the handler with reason 0x24. The stacked
  xPSR holds the interrupted context's IPSR: 78 (IRQ 62) from the interrupt, 0 from a thread.
  `k_is_in_isr()` is true in both (the handler itself runs in an exception), so it does not
  tell them apart. Stacked PC equals the handed target.
- **P3.** A C# peripheral keeps its words across the reset macro (its `Reset()` does not clear
  them); `machine.RequestReset()` from inside a write works and runs the macro; with "cut after
  n words" exactly n words of the record are in the store.
- **P4 (i).** `sys_reboot` (SYSRESETREQ): Renode resets the machine, runs the reset macro
  (so the fill), the second boot starts.
  **(ii)** Five bench resets in one run: every boot sees the previous record; wall under 15 s,
  memory under 800 MiB.
  **(iii)** A guarded stack overflow: `k_current_get()` in the handler is the overflowing
  thread; `MMFAR` lies within 64 bytes below that thread's `stack_info.start`.
- **Second fault in the handler** (for D6): an `udf` inside the fatal handler of a UsageFault
  escalates to HardFault and re-enters `k_sys_fatal_error_handler` once.
