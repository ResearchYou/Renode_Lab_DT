# sa01: the tick at the quantum boundary (Renode 1.16.1)

**Effect.** In an emulation with several machines, the timer interrupts of every machine except
the one created last are delivered at quantum boundaries, at most one per boundary. It is not
about the SysTick or uv05's smoke firmware: a hardware timer behaves the same. One machine alone
is not affected. Why Renode spares the last machine is not known.

Image `renode-lab/base:zephyr4.4.1-renode1.16.1`; four identical machines (`fw/`, `TickProbe.cs`),
10 virtual s, serial execution. Runs `sa01-main2` (most), `sa01-main` (nRF), `sa01-bpair`.

## Numbers

Own time after 10 virtual s, `first / last` machine (10 ms `k_sleep` loop edges x 10 ms):

| Tick source | 100 us | 1 ms | 10 ms |
|---|---|---|---|
| SysTick 100 Hz, ticked | 9.99 / 9.99 | 9.99 / 9.99 | 9.99 / 9.99 |
| SysTick 1000 Hz, ticked | 9.99 / 9.99 | 9.99 / 9.99 | **0.99** / 9.99 |
| SysTick 2000 Hz, ticked | 10.00 / 10.00 | **4.99** / 10.00 | **0.49** / 10.00 |
| SysTick 10 000 Hz, ticked | 9.99 / 10.00 | **0.99** / 10.00 | **0.09** / 10.00 |
| stm32 default (tickless, 10 kHz) | 9.99 / 9.99 | 9.99 / 9.99 | **9.08** / 9.99 (1) |
| nrf52840dk default (tickless RTC) | 9.99 / 9.99 | 9.99 / 9.99 | 9.98 / 9.99 |
| STM32 TIM2 alarm, 4.2 ms (2), interrupts | 2380 / 2380 | 2380 / 2380 | **999** / 2380 |
| nRF TIMER alarm, 500 us, interrupts | 19999 / 19999 | **9998** / 19997 | **998** / 19979 |

(1) Only the first machine, the probe's UART sender, which also has timeouts 3 and 7 ms apart;
the other non-last machines: 9.98. (2) Meant to be 500 us; Renode's TIM clock stayed at 10 MHz.

Lateness of the 10 ms pin edges where no time is lost: 0 to one quantum (nRF non-last: exactly
100 us, 1 ms, 10 ms; stm32 default at 1 ms: 0 to 1000 us), against 4 to 707 us of boot offset and
tick phase on the last machine. Where time is lost it grows without bound (2000 Hz at 1 ms: 10 ms
to 4.99 s).

**From outside** (`bst`/`btl` builds, input on PC12; `sa01-bpair`):

| | 100 us | 1 ms | 10 ms |
|---|---|---|---|
| GPIO, 180 pulses in pairs 100 us apart: seen, non-last | 180, lat 0 | **90**, 0.7-0.8 ms | **90**, 9.7-9.8 ms |
| same, last machine | 180, 1 us | 180, 1 us | 180, 1 us |
| UART bytes over the hub (sender first): received / latency, all receivers | all, 100 us | all, 1 ms | all, 10 ms |

Two edges inside one quantum become one interrupt. UART bytes are never merged or lost, and the
hub hands them over at the next boundary to **every** receiver, the last one too (sender last:
2 to 1001 us). Outside a timer, the last machine is privileged for the model's GPIO only.

**Sleeping and polling** (2000 Hz ticked, 1 ms, non-last): one `k_sleep(3 s)` ended 3.001 s late.
`k_busy_wait(100 ms)` took 200 ms, and `k_cycle_get_32` read 4.0 s when 8 s had passed: the cycle
counter is as wrong as the uptime. A free-running hardware counter read the true time (952 376
counts at 119 kHz = 8.00 s). Tickless: `k_sleep(3 s)` late by one quantum, `k_busy_wait` 100 ms.
(The busy runs stopped at 150 wall s, rc=124, before the non-last counter-poll loop ended.)

**Machines and settings** (2000 Hz, 1 ms): 1 machine = the last one of four; with 2, the first
behaves as with four. No change to the non-last machines from: `SetGlobalAdvanceImmediately` off,
`machine SetAdvanceImmediately`, `PerformanceInMips` 10 or 1000, `MaximumBlockSize 1`, quantum set
after the machines, `SetSeed 7`. An idle fifth machine created last makes all four lose.
`SetGlobalSerialExecution` off: all four, the last too, ran about 8 s in 10, differently in every
run (first machine 831, 817, 791 edges). **Default quantum: 100 us** (no `SetGlobalQuantum`: logs
equal to the 100 us run).

**Same run to run?** Yes with serial execution: four runs repeated in a second pod (`main2`,
`bpair`), all 8 logs of each `cmp`-equal. Serial off: all 8 differ.

## Rule for a scenario designer

On every machine but the last created, with quantum Q:
- A periodic interrupt with a period **>= Q** is kept, up to Q late. A period **< Q loses**: one
  per boundary. So: tick period >= Q (2000 Hz allows Q <= 500 us), and no hardware timer below Q.
- Tickless keeps the time across long sleeps (up to Q late) but loses when timeouts come closer
  than Q; an alarm re-armed by its own handler runs at Q.
- A model's GPIO interrupt is up to Q late and two inside Q merge. UART over a hub: up to Q late
  for everybody.
- Do not trust the uptime, the cycle counter or `k_busy_wait` of a ticked machine that loses.
- Peers running one ELF are not equal: put a trusted machine last, or keep Q far below the limits.

## Scenarios

All multi-machine references tick at 2000 Hz (500 us) or are tickless, and no quantum exceeds
500 us: **none loses time as flown**. Counts: `untouched` 4, `late by at most Q` 11, `loses time` 0.
"Limit" is the smallest timed limit of `docs/margins.json`. Boards are `stm32f4_disco` and ticks
2000 Hz not tickless (`prj.conf` of reference and trusted apps) unless said.

| Scenario | Created last (of) | Q, where | Shortest timer of the reference | Verdict, Q / limit |
|---|---|---|---|---|
| VanGate | n4 trusted OBD (n0-n4); student gateway n2 is not. `gen_resc.py:83-89` | 100 us `:26,122` | `main.c:117` `k_sleep` 1 ms | late <= 100 us: `uds-read` STmin slack 200 us, **50 %**; SpeedValid 1.235 ms 8 % |
| HALO | n1 trusted bus computer (n0, n1); student n0 is not. `gen_resc.py:63-64` | 100 us `:71,87` | `logbook.c:126` 40 ms | late <= 100 us: `hk-latency` p99 1.4 ms, 7 % |
| ColdGate | `rack`, trusted (5); student gateway is first. `gen_resc.py:38-39,82` | 100 us `:35,102` | `level1/gateway.c:49` 500 us timeout; gw is **stm32f746g** (not probed) | late <= 100 us: `bus-timing` 1.9 ms, 5 % |
| QuakeNet | the highest station, S6 (n7, n1-n6): one of six equal student stations is privileged. `gen_resc.py:186-` | none set: 100 us `:253`, `grade.py:383-385` | `main.c:413` `k_usleep(500)` | late <= 100 us: `sync-accuracy` 2 ms, 5 % |
| VoltChain | n0, the student's BMU (n1-n5, n0): privileged. `gen_resc.py:47` | 100 us `:33,76` | `bms.c:44` 1 ms | peers late <= 100 us: `measure-rate` 10 ms, 1 % |
| AquaLine | n5 trusted field node; student PLC n0 is first. `gen_resc.py:64` | 100 us `:33,82` | `bus_uart.c:102` 500 us; `:111` 100 us (one tick) | late <= 100 us: `poll-period` 20 ms, 0.5 % |
| PressGuard | hmi/net: n4 trusted HMI, both student channels not. plant: n4 = one channel, its peer n3 not. `gen_resc_plant.py:59`, `_hmi.py:73`, `_net.py:93` | 100 us `_plant.py:35` | `main.c:111` 1 ms; scan 4 ms `:463` | late <= 100 us: 20 ms, 0.5 % |
| SkyPatch | station n2 (n3, n4, n0, n1, n2): its peers n0, n1 are not. `gen_resc.py:111-118` | **500 us** `:16,130` | `radio.c:14,174` 500 us = Q | late <= 500 us: `no-silence` 25 s, 0.002 %. Q = tick: no margin |
| GridSync | `pmu3` (3 equal student nodes). `gen_resc.py:35-39` | **500 us** `:18,52` | tick 500 us, SysTick drawn +-10-100 ppm (`gs_plan.py:201`); no `k_timer` found | late <= 500 us: `holdover` 2.5 s, 0.02 %. Q = tick |
| CarpatSat | `obc`, the student's (bus, radio, obc): privileged. `gen_resc.py:146` | 100 us `:41,160` | `bench.c:159` 2 ms | peers late <= 100 us: `hk-packets` 100 ms, 0.1 % |
| GhostTag | `replay-0`, created mid-run (before it the last attacker). `generate_swarm_resc.py:160-` | 10 us `:153` | nrf52840dk tickless; `main.c:127` 1 s | late <= 10 us: no timed check near it |
| UnderDeck | one machine. `gen_resc.py:22` | default | - | untouched |
| YubiKey | one machine. `harness/renode/level*.resc` | default | - | untouched |
| PinVault (candidate) | one machine. `gen_resc.py` | default | nrf, tickless | untouched |
| GaraVoce | one machine. `gen_resc.py` | default | 1000 Hz | untouched |

For a **student's firmware**: a tick cannot be raised above 1/Q without losing on a non-last node
(above 10 kHz at 100 us, above 2 kHz in SkyPatch and GridSync, if their build lets `prj.conf` or a
`k_timer` through), and a hardware timer period below Q loses. No scenario checks this.

## The one confirmation: VanGate, from disk

`vg10/pair-l3-1555`, rows `reference@s101` and `@s202`, `output/logs`; `confirm_vangate.py`.
n3 (not last) and n4 (last) receive the same 0x300 frame; each stamps it with its own clock:

    n3 stamp - tap time of 0x300: n=599 min/median/max=-1627498/-27410/-27201 us   (s101)
    n4 stamp - tap time of 0x300: n=599 min/median/max=-1627464/-27376/-27167 us
    N3 RX t=72601 id=0x300 ...      against n4's  N4 RX t=72635 id=0x300 ...

n3's clock is 34 us behind n4's on both seeds (median -6907 against -6873 on s202): inside one
quantum, as the probe says. The gateway's own periodic frames, on the trusted tap, are all on the
100 us grid and jitter by one quantum (`cluster-period`: 49 900 to 50 101 us). The tap may stamp on
the grid by itself, so that line alone does not show the position effect. Nothing here shows a
check near failing: `uds-read`'s 50 % is a bound from the rule, not an observed violation.

## Not found out

- Why the last machine is spared; anything about stm32f746g.
- Q = tick with a tick not on the grid (SkyPatch, GridSync at 500 us) was not probed; 100 Hz at
  10 ms, 1000 Hz at 1 ms and 10 kHz at 100 us kept time.
- A 500 us STM32 hardware timer; a GPIO interrupt on nRF (none arrived in the probe).
- Side observation: with the input on PC0, Renode also raised it for edges of the output PB0
  (500 interrupts for 180 pulses; on PC12 exactly 180). Looks like EXTI ignoring the port; not
  isolated. A scenario with an input and an output on equal pin numbers should be checked.

## Reproduce

    lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware . --firmware-path /work/p \
      --cpu 2 --mem 3Gi --collect /workspace/output --id <id> --out ~/lab-runs/sa01/<dir> \
      --cmd 'cd /work/p && python3 run.py $(cat matrix.txt)'

The `bst`/`btl` specs of `sa01-bpair` are `b_q1000,bst,1000,inpin=12` and alike (`run.py`).

## Q equal to the tick (sa02)

Run `sa02-main` (Renode 1.16.1, four STM32F4, `sa02-matrix.txt`, 120 virtual s, 2000 Hz ticked,
`nvic Frequency` = 168 000 000 + 168 x drawn). The rows of the reference runs on disk (gs07, sp19,
sp19ref) come from `sa02_gridsync.py` and `sa02_skypatch.py`; all of them in `docs/sa02-*-tables.txt`.
Prediction: `docs/sa02-prediction.md`.

**Renode's SysTick runs about 10 ppm fast of the frequency it is given** (measured on the machine
that keeps time: nominal +10, +100 gives +110, -100 gives -90). So the **effective** error is
drawn + 10. On a non-last machine with Q = tick, effective > 0 gives exactly the simulator's rate
(one tick per boundary), effective <= 0 keeps its own rate, late by a 0..Q sawtooth.

Measured ppm of m0 / m1 / m2 / **m3 (last)**, and the worst edge lateness against the simulator's
time in us (it includes the drift of a clock that keeps a slow or fast rate):

| Case | drawn | measured ppm | worst lateness |
|---|---|---|---|
| a, Q=500 nominal | 0/0/0/0 | 0.0 / 0.0 / 0.0 / +10.0 | 0 / 0 / 0 / -1104 |
| b, Q=500 | +100/-100/0/+100 | **0.0** / -89.9 / 0.0 / +110 | 0 / 11000 / 0 / -13105 |
| b, Q=500 | +10/-10/0/-100 | **0.0** / 0.0 / 0.0 / -90 | 0 / 0 / 0 / 10894 |
| b, Q=500 | +100/-100/0/+10 | **0.0** / -89.9 / 0.0 / +20 | 0 / 11000 / 0 / -2304 |
| b, Q=500 | +10/-10/0/-10 | **0.0** / 0.0 / 0.0 / 0.0 | 0 / 0 / 0 / 97 |
| c, Q=100 | +100/-100/0/+100 | +110 / -90 / +9.9 / +110 | -13200 / 10800 / -1200 / -13105 |
| c, Q=100 | +10/-10/0/-100 | +20 / 0.0 / +9.9 / -90 | -2400 / 0 / -1200 / 10894 |
| c, Q=250 | +100/-100/0/+100 | +110 / -90 / +9.8 / +110 | -13000 / 11000 / -1000 / -13105 |
| c, Q=250 | +10/-10/0/-100 | +20 / 0.0 / +9.8 / -90 | -2250 / 0 / -1000 / 10894 |
| d, tickless, Q=500 | +100/-100/0/+100 | +101.6 / -103.7 / -0.6 / **+39** | -11500 / 13000 / 500 / -4606 |
| d, tickless, Q=500 | +10/-10/0/-100 | +11.6 / -7.1 / -0.6 / **-161** | -1000 / 1500 / 500 / 19375 |

Slow non-last at Q=500: against its own effective rate the edges are a sawtooth 0..500 us with a
period of 5.56 s (= Q / 90 ppm). `k_cycle_get_32` has the same rate as the uptime in b and c.
`k_busy_wait(100 ms)` (`e_busy`): 100.000 ms on the fast non-last, 100.500 on the slow one, 99.990
on the last. Tickless keeps the drawn rate on non-last within 4 ppm; the last is off by about
60 ppm (cause not looked for).

**GridSync**, reference, 12 seeds per level, each node judged alone by the scenario's checks.
pmu1 / pmu2 / pmu3, seed s11 then s2101 (L1 nvic drawn +61/-10/-90 and +80/+39/+37; L2 +16/+30/+18
and +37/+55/-99; GridClock tick ns: L1 -92/-97/-87, -34/+44/-46; L2 +20/+61/-58, -41/+70/-49):

| Number (limit) | s11 | s2101 | pmu3 - peers, mean of 12 |
|---|---|---|---|
| L1 first LOCKED (15 s) | 5.30/5.22/5.09 | 5.60/4.12/4.64 | -0.1 % |
| L1 accuracy (1000 ns) | 41/50/41 | 34/37/22 | -0.3 % |
| L2 first LOCKED (15 s) | 7.16/9.23/7.05 | 6.44/7.04/8.39 | +1.5 % |
| L2 largest error while LOCKED (1000 ns) | 327/204/305 | 211/334/339 | +0.4 % |
| L2 holdover error (8000 ns) | 709/441/468 | 186/191/236 | -0.5 % |
| L2 HOLDOVER noticed (2.5 s) | 1.67/1.63/1.66 | 1.61/1.69/1.69 | +0.3 % |
| L2 recovery (5 s) | 1.67/1.37/1.18 | 1.45/1.42/1.15 | -0.3 % |

All other rows of `margins.json`: mean within 2.1 % of the limit, except "fewest Delay_Req in a
second" (limit 2; 6.67/7/6.67 at L1, one request = 50 %). One seed alone differs by up to 48 %
(recovery), from different draws per node. The firmware answers in the same model tick on all three
(TX after RX at lag 0: 9827 / 9819 / 9804 of all). The console's time is `gc_uptime_ms` (the
model's tick count), not the kernel's: no log tells the kernel's time.

**SkyPatch**, reference, 25 seeds, n0 / n1 / n2 (last), mean; n2 against its peers in the same drawn role:

| Number (limit) | mean | n2 - peers by role |
|---|---|---|
| longest silence (25 s) | 4.76 / 4.79 / 4.50 | <= 0.07 % (the raw -1.1 % is the role mix) |
| airtime, bytes per byte (1.75) | 1.153 / 1.158 / 1.155 | <= 0.35 % |
| DATA for the image (49152 B) | 33125 / 33225 / 33132 | <= 0.74 % |
| journal lag (8192 B), journal erases (4) | 0 / 0 / 0 | 0 |

**Verdict, GridSync.** (i) No judged number is different on pmu3 by more than the draws explain.
(ii) Not true time. On pmu1/pmu2 with a drawn error >= -10 ppm (27 of 48 node-runs of the flown
seeds: 12 of 24 at L1, 15 of 24 at L2) uptime, cycle counter and busy wait read the **simulator's**
time. The scenario's true time is the model's tick count x `tick_ns`, off from it by the drawn 10 to
100 ns per ms, and every node is already given simulator time by `gc_uptime_ms()` (register 0x40 =
tick count, `GridClock.cs:292`). The leak gives nothing new. (iii) **Recommended: nothing.** Q = 250
or 100 us would restore the drawn SysTick rate (cases c) but hide nothing that `gc_uptime_ms` does
not tell; wall time for the same two probe specs: 226 / 226 / 298 s at Q = 500 / 250 / 100 (so
gs07's 49 s L1 and 75 s L2 would stay, or grow by about 30 % at 100 us; not flown), plus new
margins. An idle machine created last would make all three nodes non-last (sa01 `e_idle`), giving
the simulator rate to more nodes, not fewer.

**Verdict, SkyPatch.** (i) No: n2 is within 0.74 % of a limit of its peers in the same role.
(ii) Nothing there measures time against a hidden reference. (iii) **Recommended: nothing**; the
position effect is 10 ppm of rate and up to 500 us against limits of seconds and kilobytes.
