# C# peripheral with a timer and an IRQ (review probe, Renode 1.16.1)

Question: can a C# peripheral loaded at run time keep its own virtual-time clock and raise an
interrupt the Zephyr firmware services every time? Needed by UnderDeck (a 1 kHz plant hub)
and QuakeNet (a memory-mapped accelerometer with a FIFO).

## What it does

- [TickIrq.cs](TickIrq.cs): `IDoubleWordPeripheral, IKnownSize` in
  `Antmicro.Renode.Peripherals.Miscellaneous`. The constructor takes `IMachine machine` and
  builds `new LimitTimer(machine.ClockSource, 1000, this, "tick", 1, Direction.Ascending,
  false, WorkMode.Periodic, true, true, 1)` with `LimitReached += OnTick`: 1000 callbacks
  per virtual second. Every DIV ticks it counts a sample and sets `GPIO IRQ` high; reading
  STATUS returns the pending count and drops the IRQ (a level interrupt).
- Loaded with `include @TickIrq.cs` and
  `machine LoadPlatformDescriptionFromString "hub: Miscellaneous.TickIrq @ sysbus 0x50000000 { IRQ -> nvic@62 }"`
  (IRQ 62 is ETH, unused by the firmware). Monitor properties work: `sysbus.hub Ticks`.
- [fw/src/main.c](fw/src/main.c): `IRQ_CONNECT(62, 2, hub_isr, NULL, 0)` + `irq_enable(62)`;
  the ISR reads STATUS and gives a semaphore, a thread checks SEQ for gaps. Fixed 2 kHz tick.

## Result (`cz-tickirq1`, `run.sh`)

| DIV | Samples per virtual s | ISR calls | Samples lost (seq gaps) | Wall s for 3.1 virtual s (with start-up) |
|---|---|---|---|---|
| 1 (1 kHz) | 1000 | 1000 | 0 | 6.8 |
| 2 (500 Hz) | 500 | 500 | 0 | 6.9 |

The timer advances with virtual time (3000 ticks in 3 s, `0xC1B` = 3099 at the end of the
3.1 s run), every IRQ is serviced, and the cost of a 1 kHz interrupt is small: one machine
runs at about 1.1 wall s per virtual s after Renode's 3.5 s start-up.

```bash
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware factory/spikes/csharp-irq-probe \
  --firmware-path /work/t --cpu 2 --mem 2Gi --timeout 900 --id <id> --cmd 'bash /work/t/run.sh'
```
