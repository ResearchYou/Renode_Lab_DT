# Predictions before the first run (sk02, StackWatch fault probe)

Written from `factory/spikes/flash-reset-probe/README.md`, `factory/spikes/driver-probe/README.md`,
`~/lab-audit/skypatch`'s `Resc.power_cut` (`labkit/resc.py`), `carpatsat/SPEC.md` (MappedMemory MRAM at
0x60000000), the flash probe's reset table, and knowledge of Zephyr 4.4 and Cortex-M fault handling.
No Zephyr `fault.c`/`fatal.h` or Renode source had been opened when this was committed.

- **Q1 (faults raised).** All five faults are expected to enter a Zephyr fault handler: (a) null store
  gives a precise BusFault (or escalates to HardFault if configurable faults are off) because 0x00000000
  is not writable RAM on this image; (b) a call to an odd unmapped address gives a BusFault/IBUSERR (or
  MemManage IACCVIOL if an MPU region covers the fetch) and, if the address is odd but bit 0 is the Thumb
  state, the fetch still faults; (c) `udf` gives UsageFault UNDEFINSTR; (d) divide by zero with
  `SCB->CCR.DIV_0_TRP` set gives UsageFault DIVBYZERO; (e) an unaligned word access with
  `SCB->CCR.UNALIGN_TRP` set gives UsageFault UNALIGNED. Zephyr enables the configurable fault handlers
  in SHCSR and its `fault.c` prints a banner and registers; the wrong case would be Renode logging a
  warning and continuing for (d)/(e) if CCR trap bits are not modelled. Expect no Renode hang.
- **Q2 (what a handler reads).** CFSR will show the matching bit per fault (PRECISERR for (a),
  IBUSERR for (b), UNDEFINSTR for (c), DIVBYZERO for (d), UNALIGNED for (e)); HFSR will show FORCED
  only if a configurable fault escalates. BFAR should equal 0 for the null store (with BFARVALID set) and
  the bad target for an instruction-fetch BusFault may leave BFAR invalid; MMFAR is 0/unset unless an MPU
  fault occurs. Stacked PC should be the address of the faulting instruction for (a) and (c)-(e), and
  the branch/invalid target question for (b): expect the stacked PC to be the call instruction or the
  branch target depending on whether the fault is reported at the branch or at instruction fetch; the
  printed pre-fault label address should match for (a) and (c)-(e) (same instruction or the store/call
  instruction, not +2/+4) and may differ for (b). Stacked LR should be the caller's return address.
- **Q3 (stack overflow).** With `CONFIG_MPU_STACK_GUARD=y`, expect a MemManage fault (MSTKERR/DACCVIOL)
  as soon as the stack pointer crosses the guard region, if Renode 1.16.1 models the ARMv7-M MPU.
  The MPU is expected to be at least partly modelled (Renode has an ARM MPU peripheral in recent
  versions); whether the STM32F4 model wires it is what the write-then-fault test checks; guess: guard
  works. With `CONFIG_STACK_SENTINEL=y` only, the canary is checked on context switch, so a tight
  recursion with no yield may corrupt silently until a switch or a crash; if the sentinel is checked on
  exception/interrupt it may report a fatal "stack sentinel" error, but not a hardware fault vector.
  With neither, expect silent corruption (probably a BusFault/HardFault when the stack reaches
  unmapped memory, or a hang) rather than a clean MemManage.
- **Q4 (record survives reset).** A 32-byte record in a `Memory.MappedMemory` window at 0x60000000 is
  plain RAM in Renode's machine, outside the STM32 RAM regions, so it should survive `machine Reset`
  plus `ram_fill` byte for byte, as CarpatSat's MRAM proved. A `.noinit` RAM record is zeroed by
  `LoadELF` in the reset macro and overwritten by the RAM fill, so with the full `power_cut` (reset
  macro LoadELF + fill) expect it NOT to survive; without the fill, `LoadELF` alone is still expected
  to zero `.noinit` (flash-reset-probe found this), while plain `machine Reset` without the macro keeps
  it but may leave the CPU halted; if a different ELF is loaded in the macro the old ELF's RAM could
  survive, so expect the without-fill result to be explained by whether `LoadELF` zero-fills. Internal
  flash (one page, sector 11) should also survive `machine Reset` and fill (flash-probe found flash
  kept, writes instant, and program-only-1-to-0 not enforced). The `.resc` should be able to dump the
  0x60000000 window to a file with `python` and `machine.SystemBus.ReadBytes`, so the trusted side can
  read the record without the firmware.
- **Q5 (trusted injector).** A small C# `IDoubleWordPeripheral` at an unused bus address (e.g.
  0x50000000) can hand out a drawn pointer/operation when the firmware reads its registers, with a
  `LimitTimer` or on-read logging of virtual time. Expect BFAR for a store through the handed pointer to
  equal the model's logged pointer on all five draws; for a call to a handed odd address the stacked PC
  is expected to be the firmware's call site or the target, and BFAR likely invalid, so "equal" will be
  reported for the register form that actually carries it (BFAR/MMFAR for stores, stacked PC target if
  the CPU stacks the target address).
- **Q6 (repeatability and cost).** With serial execution, a fixed quantum, and deterministic fault
  entry, the three fault-record-reset-dump cycles in one run should produce byte-identical UART logs
  and dumped windows across the two runs (`cmp` equal), as driver-probe's model logs did. Expect the
  pod to take roughly 30-60 s of Renode plus builds (five to ten Zephyr builds, ~20-30 s each), and
  peak memory around 0.9-1.5 GiB including the build, well under the 2 GiB request.