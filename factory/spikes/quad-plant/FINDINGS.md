# UnderDeck quad-plant spike: findings

Questions: `/home/cez/workhorse/plans/renode/qd-sp1-quad-plant.md` (Q1-Q6). Run everything with:

```bash
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware factory/spikes/quad-plant \
  --firmware-path /work/qd --cpu 2 --mem 3Gi --timeout 1500 --id <id> \
  --cmd 'cp -r /work/qd /tmp/qd && cd /tmp/qd && bash run_spike.sh /tmp/qd/out'
```

## Review of qd-sp1 (runs cz-qd-fix1..4)

qd-sp1 ended at its time limit with no report. Its hub and firmware had five faults, fixed in
review:

1. `StartRun` ended in a debug `throw new System.Exception("probe start")`, and the physics
   timer had no `LimitReached` handler: no physics, no CSV.
2. The IMU IRQ was a 1 us low pulse from a second timer that then stayed high. On a level NVIC
   line that is "always pending". Now the line goes high on an IMU sample and low when STATUS
   is read, as in `../csharp-irq-probe` (cz-tickirq1). The line is 62, the probe's line; 65 is
   wired to `can2` in the stock `.repl` (`[0-3] -> nvic@[63-66]`, cz-repl-irq1).
3. The firmware indexed a `uint32_t *` with byte offsets (`HUB[REG_STATUS]` read 0x50000010),
   so STATUS was never read, the level never dropped and the ISR re-entered forever: 36 wall
   s per virtual s and no thread output (cz-qd-fix1, fix2). Now `HUB(REG_STATUS)`, and the ISR
   reads STATUS itself and hands the bits to the thread (`take_status()`).
4. `-DAPP_MODE=<n>` never reached the C code (Kconfig defines `CONFIG_APP_MODE`); every build
   was mode 1. Now `-DCONFIG_APP_MODE=<n>`.
5. The run length was fixed at 1000 ticks and the CSV's `t_us` was the tick count. Now the run
   ends after `RunSeconds` and `t_us` is in microseconds.

## Q1: IRQ from the C# hub (cz-qd-fix4)

- Pass: 1450 samples in 2.9 virtual s (500 per virtual s), `gaps=0`, ISR calls = IMU seq.
- 3 virtual s in 7.1 wall s including Renode start; the whole job peaked at 0.87 GB.
- The calls that work:
  - `new LimitTimer(machine.ClockSource, 1000, this, "physics", 1, Direction.Ascending, true, WorkMode.Periodic, true, true, 1)`
    plus `LimitReached += OnPhysicsTick`;
  - `{ IRQ -> nvic@62 }`;
  - `IRQ_CONNECT(62, 0, hub_isr, NULL, 0)`.
- CSV: 300 rows, `t_us` in steps of exactly 10000.

## Q2: PWM read-back from TIM3 (qd-sp1b2)

- `pwm_set(pwm, 0, ...)` fails: STM32 PWM channels are numbered 1-4. `set_pulses` now calls
  `pwm_set(pwm, i + 1, ...)`.
- The read-back is the real TIM3 through the system bus,
  `machine.GetSystemBus(this)` once in the constructor and then `ReadDoubleWord(0x4000042C)`
  (ARR) and `0x40000434..0x40000440` (CCR1..4) on every physics tick. `GetSystemBus` compiles
  first try; no fallback registers were needed. `IBusController.Log` does not exist: log
  through `this.Log` and pass the bus value in.
- **Renode's TIM3 does not tick at the overlay's 84 MHz.** A 1000 us pulse (`PSC` 84) leaves
  CCR1 988 with ARR 2469, i.e. a 241.795 MHz TIM3 clock (`CCR = us * 241.795`). At 84 MHz CCR
  would be 82.8 for that pulse and `248` for 2500 us, which is why every row was "off".
  ARR is still 2469 (2500 us), so the period is right; only the clock differs. The hub
  converts with the measured 241.795 MHz, which reads 1000/1250/1500/2000 us back exactly.
- After the conversion the CSV follows the PWM (qd-sp1b2-q2-7 and later).
- Still open: the Q2 *check* never matched, because Zephyr's `set_pulses` writes the four
  channels one by one and a bus snapshot can catch a half-updated set (1500,1000,1000,1000).
- `run_spike.sh`'s `mem_kb` was the memory of the `timeout` wrapper (about 1.6 MB), not of
  Renode; it is now `/usr/bin/time -v` ("Maximum resident set size"), about 0.7-0.8 GB.
- Still open: in the first full run (qd-sp1b2-all) the TIM3 read-back of the *later* runs never
  saw a value change: every plane stuck at 8 us from 10 ms on even while the firmware
  printed 1000-2000 us. The whole Q4 column of that run is therefore not usable.
- Second finding of that run: the first read (tick 1) returned 65535 on CCR1..4 even though
  the firmware probe read 0xFFF at main; they do settle by tick 3, so SamplePwm retries.

## Q4: closed loop (qd-sp1b2-q4-*)

- The plant only stepped physics once `MODE` was non-zero; it now steps on `armed` alone.
  `k_uptime_get_32()` is in ms, not ticks.
- The craft armed, commanded `sp=1500` and stood still (q4-11): full power was below the
  1.40 kg weight, so the feed-forward 0.60 could only fall with altitude. Two firmware fixes:
  hover feed-forward 0.55, and the reference altitude is re-taken when arming instead of
  being the unseeded first baro reading (the ground row is a random 100 kPa offset).
  After them it leaves the pad (q4-12 onward).
