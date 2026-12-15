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
- The Q2 check missed because Zephyr's `set_pulses` writes the four channels one by one and a
  bus snapshot could catch a half-updated set, and because of the boot-time write loss above:
  the q2 ramp's step 0 (1000,1000,1000,1000) was written before the first physics tick, and the
  hub only accepted a write once `motorRegTick != 0`, so that set was dropped. The hub now
  tracks "a MOTOR register was written" with a flag (not the tick number) and `run_spike.sh`
  compares the CSV fields numerically and strips the `\r` from the uart lines. Q2 is now
  8/8 steps matched (qd-sp1b2-all-6, `steps=8 matched=8 missed=0`).
- **MOTOR0..3 fallback (plan Q2):** In mode 4 the `systemBus.ReadDoubleWord(0x40000434.., this)`
  read-back is stale after the first write: it repeats old CCR values (the bus read froze after
  each write at 5-8 us, q4-26, q4-44) while TIM3 itself goes on. The firmware's `set_pulses`
  therefore also writes the commanded pulse in microseconds to the hub's fallback registers
  `MOTOR0..3` (0x30..0x3C), and the hub uses those values for the physics (and the CSV) as soon
  as one of them is written; TIM3 CCR decode (with the 241.795 MHz clock) is used while
  `MOTOR0..3` are unwritten, so the Q2 ramp still exercises the TIM3 path. `QuadPlant.cs` was
  also made an `IWordPeripheral`/`IBytePeripheral` so the writes land whatever width Zephyr uses.
- After the fallback the closed loop flies (qd-sp1b2-q4-117..all-6). The firmware's altitude
  sign was wrong: `BARO_P = p0 - 11.9 Pa/m * z`, so `h = est.ref - est.alt_f` and
  `vz = -est.vz_f`; gain 0.10/0.08, hover 0.55. `LOOP` writes `seq | 0x80000000` in
  `control_step` so the plant leaves ramp mode on the first control step.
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

## Q4: closed-loop 50 virtual s, cost and determinism (qd-sp1b2-all-6)

Run: `./.lab run ... --id qd-sp1b2-all-6 --cmd '... FLY=1 bash run_spike.sh /tmp/qd/out'`
(the acceptance command); `q4a` and `q4b` are two mode-4 runs, seed 1234, 50 virtual s each.

- Altitude z (m) at 5/10/20/50 s: **0.431, 7.783, 5.567, 41.271** (the last climbs after the
  38 s barometer-stuck fault; the error is 0 at ~50 s: `est.ref - est.alt_f` reads the stale
  altitude as constant, so the controller keeps climbing). At 8 s the set point steps 1.5 -> 6 m.
- Cost: `q4a` wall 53.78 s, `q4b` wall 53.78 s; **wall s per virtual s = 1.1** (both).
  Peak memory of the job 1.68 GB (`memory_peak_bytes` 1682894848; `mem_kb` 1467600/1460448 for
  the two runs). One run of 50 virtual s takes under a minute of wall time, well inside the
  3-minute design target.
- Determinism: the two runs' `plant.csv` are byte-identical (`Q4 csv identical between the two
  runs: yes`), 5001 lines, 10000 us steps, uniform 99 rows (1000,1000,1000,1000).
- The loop runs: the Q4 z trace moves by the second with set-point still at 1.5 m (0.85, 2.08,
  1.46, 0.43, 1.11, 1.80, 1.17 m at 2..8 s) and with the 6 m step (7.78 at 10 s), reacts to
  the 14 s gust, the 20 s buoy drop and the 26 s brownout (26 s: 6.71 m, 27 s: 3.88 m, 28 s:
  0.00 m, 29 s: 4.92 m, 30 s: 8.20 m), and climbs after the 38 s barometer fault. Hover errors
  of 0.4-1.5 m remain: the controller is a crude P+D with no integral action (the spec section
  8 says a tuned reference should hold +-0.05 m), which is enough for the spike.
- `q4a`/`q4b` hold-window means (us): 5-8 s 1.244 m, 12-14 s 5.207 m, 22-26 s 6.386 m.
- Two earlier 50 s runs (qd-sp1b2-all-2 with the old bus read-back, qd-sp1b2-all-3/4/5 with
  the unflushed CSV tail) gave wall_per_vs 1.1-1.2, mem ~1.4-1.45 GB. The CSV used to end
  with a partial line ("4991") because the writer was not flushed in `EndRun`; it is now
  flushed and closed, so the last row is 50000000 us.

## Q5: loop latency (qd-sp1b2-all-6)

- `LATENCY n=24999 min=20 median=28 max=122 us` in both `q4a` and `q4b` (one sample per
  `LOOP` write while the control thread runs, at 500 Hz for 50 s = 25000 samples). Median
  28 us is far below the 300 us `loop-timing` budget in the spec, and 99%+ of samples are
  under one 2 ms IMU period (max 122 us).
- Compare with Q1's idle loop (qd-sp1b2-all-6 q1: wall 6.79 s for 3 virtual s, 2.3 wall s per
  virtual s; q4a 53.78 s for 50 virtual s = 1.06 wall s per virtual s). The 3 s Q1 run is
  dominated by Renode's startup (~4 s): solving 6.79 = S + 3r and 53.78 = S + 50r gives
  S ~ 3.7 s and r ~ 1.03 wall s per virtual s for the closed loop versus ~1.0 for idle. The
  500 Hz loop does not leave the CPU idle in the sense of saving wall time -- Renode is
  effectively single-speed real-time regardless -- but the extra cost of the loop over an
  idle machine is small: the loop spends 28 us median per step in the guest on a 2 ms period.
- The `LOOP` write itself is the measurement: the hub records `VirtualUs()` when the write
  arrives against the `IMU_SEQ` sample time, so it includes the guest's control step and the
  hub's MMIO latency.
- **Q5: the loop latency is median 28 us, max 122 us (n=24999) in qd-sp1b2-all-6**, i.e. the
  500 Hz control thread keeps up with the 2 ms IMU period; the plant's idle Q1 loop (2.3 wall
  s per virtual s at 3 s, startup included) and the closed loop (1.1 wall s per virtual s at
  50 s) are about the same per virtual second once the ~3.7-4 s Renode startup is removed.

## Findings for SPEC.md

- Section 3: the motor command should document the fallback registers `MOTOR0..3` at 0x30..0x3C
  (write the commanded pulses in us, readable) beside TIM3 CCR1..4, because Renode's TIM3 bus
  read-back is stale after the first write in a closed loop.
- Section 3: add that `LOOP` bit 31 marks the end of the startup ramp and that the Q2 ramp is
  what exercises the pure TIM3 read-back.
- Section 3/9: the IRQ line verified is NVIC 62.
- Section 4: the barometer formula is `p0 - 11.9 Pa/m * z`, so altitude above the arming
  reference is `ref - alt`.
- Section 5/7: the plant has no barometer data in `kind`; SPEC's section 8 expected numbers
  (0.05 m RMS) need a tuned reference with integral action; the spike's crude P+D gives
  ~0.4-1.5 m errors.
- Section 4: Renode's TIM3 counts at ~241.795 MHz, not the overlay's 84 MHz; the hub converts
  with the measured clock (or reads MOTOR0..3 directly).
