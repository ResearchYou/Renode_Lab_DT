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

## Q2 so far (cz-qd-fix4)

- `pwm_set(pwm, 0, ...)` fails: STM32 PWM channels are numbered 1-4.
- The CSV's four motor columns are the last `LOOP` value, not TIM3. Read-back is still open.
- `run_spike.sh`'s `mem_kb` is the memory of the `timeout` wrapper (about 1.6 MB), not of Renode.
