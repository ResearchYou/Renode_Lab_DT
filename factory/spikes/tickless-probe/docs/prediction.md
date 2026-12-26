# Tickless probe (sk01): predictions written before the first run

Predictions from reading `factory/plans/CANDIDATES-S3.md` C1 and section 5 (items 3, 16),
`factory/spikes/driver-probe/` (README, `ProbeDevices.cs`, `q3`/`q4`/`q7`), `factory/spikes/uart-irq-probe/`,
`~/lab-wt/tidemark-scn/docs/TRUSTED.md` and `trusted/renode/TM24.cs`, and the last ten lessons of
`factory/results/LEDGER.md`.  No run had been made when this file was written.  Every number below
is a guess to be checked against the runs; none is used as a limit.

Bench assumptions: one `stm32f4_disco` machine, Renode 1.16.1, Zephyr 4.4.1, global quantum
100 us, `SetGlobalAdvanceImmediately true`, serial execution, a C# model on the bus with a
`LimitTimer` and (where needed) an IRQ line into the NVIC, UART traffic logged by a C# peer with
virtual microseconds (`machine.ElapsedVirtualTime`).  A UART write is instantaneous in virtual
time (`TRUSTED.md` has `dur_us=0` for SPI; `uart-irq-probe` says the baud rate is not emulated).

## Q1: does the kernel stop ticking?

Configuration: one firmware, `k_sleep(K_SECONDS(1))` in a loop, built with
`CONFIG_TICKLESS_KERNEL=y` and `=n`, same `CONFIG_SYS_CLOCK_TICKS_PER_SEC` (the driver-probe
uses 2000; default is 1000).  Predicted, over 10 virtual s:

- Ticking (`=n`): SysTick fires once per tick, so 10000 (at 1000 Hz) or 20000 (at 2000 Hz)
  interrupts; each enters `SysTick_Handler` -> `sys_clock_announce`, so a high, roughly flat
  executed-instruction count and a wall time near the 25 wall s per virtual s spinning rate
  only if the idle loop spins; with idle `WFI` Renode may skip the sleep between ticks, but the
  1 kHz wake still costs more wall time and instructions than tickless.
- Tickless (`=y`): Zephyr programs SysTick as a one-shot for the next kernel timeout, so about
  one SysTick per `k_sleep(1 s)` wake, i.e. 10 (maybe 9 to 12 allowing the start-up timeout and
  a re-arm inside the scheduler), an executed-instruction count several times lower than the
  ticking build, and a much lower wall time because the CPU is halted between the one-shots and
  Renode can advance virtual time in large steps (`aql-memprobe5` WFI skipping: 6 machines over
  6 v s in 28 s wall vs 25 wall s per v s).
- Separating facility without trusting firmware: `cpu ExecutedInstructions` read at t=1 s and
  t=10 s through a C# model's timer/CPU reflection, and if accessible the SysTick timer's
  event count (`CortexM`'s SysTick `LimitReached` or NVIC exception-entry hook).  If neither
  SysTick counter is reachable from a C# model nor `.resc`, the separating quantity is
  `ExecutedInstructions` per virtual second plus wall seconds; that is the fallback answer.

## Q2: wake by UART

MeterPeer on USART2 sends a 4-byte request at 20 drawn times over 20 virtual s (gaps 200 ms to
3 s); firmware sleeps in `k_sem_take(K_FOREVER)` and the UART RX interrupt's work item answers 4
bytes.  Predicted last-byte-to-first-answer time:

- Both builds: roughly 100 us (one Renode quantum) plus scheduler/work-item cost, i.e. about
  100 to 400 us, with the same order as driver-probe Q3's 101 us IRQ-to-read.  The UART write is
  at t=0 in model time; `SyncTime` adds 1 us to a model-side read.
- Tickless: not late by a tick (1 ms at 1000 Hz, 500 us at 2000 Hz).  Zephyr's tickless idle
  path leaves interrupts unmasked and the UART RX IRQ wakes the CPU from WFI at once; the
  scheduler timer is re-armed from the ISR/work path.  Risk carried from CANDIDATES section 5
  item 3: a tickless kernel might wake for the UART IRQ but return to the thread late if the
  next timeout is not reprogrammed, giving some requests a latency near a tick or a lost wake;
  I expect zero lost requests in either build.
- Ticking: about the same 100..400 us (the ISR preempts the sleeping thread immediately); no
  tick quantisation on the interrupt wake path itself, only on `k_sem_take` timeout handling.

## Q3: wake by an edge

Peer raises a level IRQ line (NVIC line 62 as in driver-probe Q3) at 20 drawn times; firmware
reads the model's status register in the handler's work item.  Predicted:

- Both builds: edge-to-status-read latency 101 us, as driver-probe Q3 measured (raw 100 us
  quantum + 1 us `SyncTime`), identical logs on two runs.  Tickless does not change an external
  IRQ wake; if the work item is a plain system workqueue item (priority -1) it preempts the
  sleeping main thread at once.  No lost wake in either build.

## Q4: wake by its own timer while tickless

`k_sleep(K_MSEC(1000))` twenty times; peer sees a GPIO toggle or a UART byte after each.
Predicted period in virtual microseconds:

- Ticking at 1000 Hz (or 2000 Hz): sleep is rounded to tick deadlines, so each period is 1 s
  plus 0 to one tick (1000 to 2000 us at 1000 Hz; 0 to 500 us at 2000 Hz) of rounding and ISR
  wake latency; the minimum is near 1000 ms and the maximum up to one tick plus ~100 us above
  it.  If the rounding is consistent, no accumulated drift; the median is about half a tick
  late.
- Tickless: SysTick is programmed to the exact timeout, so each period is 1000 ms plus one
  quantum of wake latency (~100 us), min median max within a few tens of microseconds, small
  jitter, and no drift over twenty periods.  A tickless kernel that backs up the timeout by one
  tick or rounds up to ticks would instead show periods near 1,000,500 or 1,001,000 us every
  time (drift of 10..20 ms over twenty); I expect exact 1,000,000 plus ~100 us because the
  SysTick driver computes the cycle count from the requested ticks.

## Q5: can a trusted model tell sleeping from polling?

Three firmwares all answer correctly: (a) sleeps on a semaphore, (b) polls the UART status
register in a loop with `k_yield`, (c) polls with `k_msleep(1)`.  Over the same 20 virtual s,
predicted:

- UART/register accesses seen by the model at USART2: (a) a few per request (each RX byte plus
  the status/data reads in the ISR: order 100 to 400 accesses for 20 requests), (b) millions
  (a tight `k_yield` loop reading the status register every few microseconds at Renode's
  100 us quantum: ~10^5 to 10^6), (c) about 20000 polls times register reads (order 20000 to
  40000).  The count separates a from b by about 100x to 10000x and a from c by about 50x to
  200x; b vs c by 10x to 100x.
- Instructions executed: same order: (a) low, (b) highest by 100x+, (c) intermediate.
- SysTick count (if reachable): ticking builds equal; tickless (a) about one per timeout plus
  request (order tens), (b) misses ticks only for its poll loop's own sleeps? `k_yield` with no
  timeouts still takes the periodic tick unless tickless arms a timeout; if (b)/(c) are run with
  the tickless build, (c)'s `k_msleep(1)` arms 1 ms timeouts so SysTick fires ~20000 times; (a)
  ~40.  Wall seconds: (b) about 25 wall s per virtual s = ~500 s (LEDGER/rule 6); (a) and (c)
  much lower (a few to tens of wall s) because of WFI/timeout skipping.
- Same on two runs: yes, model access counts and SysTick counts are deterministic; wall seconds
  vary by node load (LEDGER 00:21, up to 1.5-2x; CarpatSat 108 vs 141 s), so the access count and
  instruction count are the stable separators, wall time only an order-of-magnitude hint.

## Q6: repeatability and cost

Q2 run twice in one pod, 30 virtual s asleep with ten requests: predicted byte-identical peer
logs (`cmp` identical), as `driver-probe` q3/q4 and TideMark model logs are byte-identical
across runs; Renode wall time roughly 5 to 30 s for 30 v s of sleeping (WFI skipping; TideMark
level 2 30 v s took 26.3 s wall), pod target peak about 0.9 to 1.0 GiB including the build,
matching driver-probe q7 (974 MiB pod peak) and TideMark (0.91 to 0.93 GiB).