# GridSync: microsecond time for the phasor units of a 400 kV corridor (design spec)

Branch: `stm32f4-multi/ptp-lite-sync` (roadmap row 12). Image tags `...-l1` (course lab) and
`...-l2` (hackathon), one tree, build argument `LAB_LEVEL`. Status: build (matrix partly run).

The central design decision: **time in this scenario is computed by one trusted C# model, not
measured by Renode.** The model owns each node's clock, stamps every message with the same
arithmetic it later uses to judge the clock, and so the grading is exact to the nanosecond
although Renode delivers interrupts with an error of up to one quantum (100 us).

> **Corrections from the build (25 Dec, lane G1; the tree is branch `gridsync/scenario`, images
> `gs03-l1`, `gs03-l2`).** Where a line below disagrees with this list, the list and the tree win.
> 1. **Line 70, the 1 ms tick.** With exact ticks a firmware reads its own frequency error by
>    rounding the difference of two clock reads to whole milliseconds: `redteam/true_time` passed
>    all of level 1 that way on 5 of 5 seeds. The tick is now off by a drawn amount (10 to
>    100 ppm), SysTick too; with that the tree fails on 5 of 5.
> 2. **Line 109, R11.** 2 to 10 requests per second left 10 % of margin (9 is normal): now 2 to 12.
> 3. **Lines 275-276, holding `adj` instead of the integral.** "2 us, below R8" holds only for a
>    soft servo; with gains 2.8 and 2 it broke `holdover` on some seeds. The mutant stays as class
>    `not-required` and the statement says which rate to hold.
> 4. **Line 343.** The Delay_Req carries the master's 10-byte portIdentity in its body (54
>    bytes); there is no 8-byte trailer.
> 5. **Line 206, the baseline** is `build` and `trusted-inputs` at both levels: the starter's host
>    suite is red and ends the run.
> 6. **Line 127.** Draws are indexed by the Sync that is current, not by the ordinal of the
>    request, or a firmware that sends more requests moves the stimulus.
> 7. **Interface, new against section 7:** `exchange_start`, `exchange_sent`, `exchange_offset`,
>    `masters_announce`, `masters_best`, `servo_hold`, `quality_lost`, `src/state.h`, an uptime
>    register that counts ticks; `gc_tx` returns the departure stamp; the Announce fields are at
>    the IEEE offsets.
> 8. **Checks:** `trusted-inputs` and `run-completes` were added: 11 at level 1, 15 at level 2.
>
> Open risk, no tree tries it yet: Renode runs a fixed number of instructions per simulated
> second, so a firmware that counts its own loops over many ticks could estimate its crystal's
> error. Source: `~/lab-reports/20261225/G1.md`.

Numbers in this spec come from `limits.py` (offline model, this directory, tested by `test_limits.py`) and from probe
`s1-probe-3` (`probe/`). "Not checked" marks a citation nobody has compared with its text yet.

## 1. Story, goals, what the student writes

A fault on the 400 kV line between Portile de Fier and Resita once split a power grid because
the operators saw the phase angle between the two ends too late. (Fiction, and the statement
says so.) The operator now installs phasor measurement units (PMUs) in three substations. A PMU
compares the phase of the local voltage with a clock; at 50 Hz one microsecond of clock error is
0.018 degrees, so the three clocks must agree to a microsecond over cheap crystals that are off
by up to 50 ppm, that is 50 us in every second. The GPS receiver is in one control room only; time travels
over the substation network with a small profile of the Precision Time Protocol (IEEE 1588).

The student writes the time firmware of the PMU: the same ELF runs in all three substations.

Learning goals:
1. compute offset and path delay from the four stamps t1..t4, and say which assumption (a
   symmetric path) the formula hides;
2. parse and check a binary, big-endian protocol: message types, sequence ids, identities, a
   48+32 bit time stamp, a fixed-point correction field;
3. discipline a clock with a PI servo: what the integral learns, why a clock is slewed not stepped;
4. separate measurement noise with outliers from the signal (level 2);
5. hold time when the reference is lost, and say honestly how good the clock is (level 2);
6. choose between time sources by an ordered comparison (level 2);
7. test numeric code on the host before it runs on the target.

Zephyr itself ships a PTP stack (`subsys/net/lib/ptp`, seen in `s1-probe-3`). It needs a network
driver and does not run on this port, but students may read it; the statement says so.

What none of the existing ten teaches: two-way time transfer, a frequency servo, clock
quality as an output. QuakeNet has a one-way beacon at 2 ms; here the limit is 1 us and the
path delay itself (6 to 20 us) must be measured.

## 2. Topology and models

Three Renode machines `pmu1..pmu3` (STM32F4, Zephyr 4.4.1, board `stm32f4_disco`), all running
the participant's `pmu.elf`. Each has its own instance of the trusted peripheral `GridClock`
at 0x50000000, IRQ on NVIC line 62. An instance contains: the node's crystal and its hardware
clock (PHC), the time stamping unit, the path to the grandmasters, the grandmasters
themselves, the fault plan, and the evidence log. The machines do not talk to each other and no
trusted firmware exists: agreement of the three clocks follows from each one's error to true
time. USART2 is the participant's debug log (shown, never graded).

| Model | Needed for | State |
|---|---|---|
| `Miscellaneous.GridClock` (new C#, about 600 lines) | everything trusted | mechanism CONFIRMED in small by run `s1-probe-3` (`probe/ClkProbe.cs`: three nodes, crystals +30, -45, +7 ppm, a PI servo in Zephyr, true error below 0.1 us from 8 s to 12 s); full model to build |
| run-time C# with `LimitTimer` and an IRQ into the NVIC | message arrival, truth log | CONFIRMED: `factory/spikes/csharp-irq-probe` (`cz-tickirq1`), `quad/trusted/renode/QuadPlant.cs` |
| `sysbus.nvic Frequency` per machine | CPU clock with its own error | CONFIRMED: QuakeNet `trusted/tools/gen_resc.py:155-173`; and `s1-probe-3` |
| `cpu.repl` without any other time source | section 5, evidence | CONFIRMED by `s1-probe-3`: with the stock file TIM2 counts exact true time (100,009,000 counts at 10 MHz after 10.0009 s, on all three nodes); with `sed` moving the 14 timers, RTC and IWDG to `@ none` (they must stay as objects, `rcc` refers to `rtc`) or with `sysbus Unregister`, TIM2 reads 0 and nothing else changes |
| `UART.STM32_UART` file backend | debug log | CONFIRMED: every scenario |

**No other clock may tell the truth.** The stock platform file has 14 timers, an RTC and an
IWDG that run on exact virtual time whatever `nvic Frequency` says (list: `s1-probe-1`). A
participant who measures the PHC against TIM2 gets a perfect frequency reference and passes
holdover without a servo. The lab's platform file takes them off the bus; SysTick runs on the NVIC
clock, which gets its own error, drawn independently of the PHC's crystal; the DWT cycle
counter reads 0 in this Renode (`s1-probe-3`). Mutant `tim2_reference` proves the hole is closed.

Clock arithmetic in the model: `phc(t) = phase + dt + dt * (osc_ppb + adj_ppb) / 1e9` from the
last rate change; the crystal is advanced every 1 ms tick. All in integer ns plus a fractional
remainder (`decimal` or `Int128`), never `double` for an absolute time: 1.79e18 ns has only
256 ns of resolution in a double.

Virtual time stands still while firmware runs inside one translation slice: eight consecutive
reads of the model's clock return the same nanosecond, and ISR to thread is 0 to 2.8 us
(`s1-probe-3`). So a software stamp would be nearly perfect in Renode; the model's drawn IRQ
delay (section 4) puts the real error back. The statement must not ask students to measure latency.

## 3. Messages and requirements

Wire format: IEEE 1588-2008 layout of the header (34 bytes) and of Sync (0x0), Delay_Req (0x1),
Follow_Up (0x8), Delay_Resp (0x9), Announce (0xB), written out byte by byte in the statement;
the statement, not the standard, is binding. Two-step: Sync carries no time, Follow_Up carries t1.
`correctionField` (int64, ns x 65536) is the time the message spent inside a switch; it must be
subtracted: `t2 - t1 - corr(Sync) - corr(Follow_Up)` and `t4 - t3 - corr(Delay_Resp)`.
Sync 8 per second, Announce 2 per second.

    ms = t2 - t1 - corrections         sm = t4 - t3 - correction
    delay = (ms + sm) / 2              offset = ms - delay - asymmetry
    asymmetry = (delay_ms - delay_sm) / 2, from the cable record register (level 2; 0 in level 1)

**Failure rates.** "0 of 2000" means `limits.py --runs 2000` (one node per run): the 95 % upper
bound is 3/2000 = 0.15 % per node, and because the worst draw is far from the limit the true
rate is much lower; the "worst" column says how far. "0 by construction" means the rule is
stated on integers the node receives, or the timing chain is bounded by arithmetic.

| # | Requirement | Number | Source of the number | Correct solution at that number |
|---|---|---|---|---|
| R1 | First `LOCKED` | within 15 s of boot | Servo time: after the first step a crystal error f gives e(t) = f t exp(-w t) with w = sqrt(ki) (critically damped). f = 50 ppm, ki = 2/s^2: peak 13 us at 0.7 s, below 0.4 us after 4.5 s; plus 1 s for eight good samples = 5.5 s. Limit = 2.7 times that, so that slower servos pass | L1 0 of 2000, worst 5.75 s; L2 0 of 2000, worst 6.12 s |
| R2 | Clock error while a valid source is present, from 15 s | below 1 us | C37.118.1 allows 1 % total vector error: asin(0.01) = 0.573 deg = 31.8 us at 50 Hz for everything. The clock's share is set to 1/32 of it, the 1 us class of the power profile IEC 61850-9-3 (not checked against the text) | L1 0 of 2000, worst 0.16 us; L2 0 of 2000, worst 0.39 us (61 % margin) |
| R3 | Honest flag: `QUALITY = LOCKED` only while the error is below 1 us | at every 10 ms sample | same as R2; PMU data carry a time-quality field that protection relays trust | L1 worst 0.22 us, L2 worst 0.52 us; 0 of 2000 each |
| R4 | `LOCKED` for at least 95 % of the steady window | 95 % | R3 alone is met by never claiming. 5 % of 20 s = 1 s = the flag's own re-entry time (8 exchanges) after one mistaken drop | 0 of 2000, median and worst 0 % unlocked |
| R5 | No step of the clock after the first `LOCKED` | 0 steps | A phase step inside a one-cycle phasor window is a false grid event. The largest error a correct node must remove later is R8's 8 us; at 40 ppm that takes 0.2 s, so slewing is always enough | 0 by construction: `STEP` is a register write the firmware chooses |
| R6 | Rate error after the first `LOCKED` | below 50 ppm | C37.118.1 steady-state frequency error 5 mHz at 50 Hz = 100 ppm (not checked against the text); the clock gets half | L1 worst 0.44 ppm, L2 worst 6.1 ppm; 0 of 2000 each |
| R7 | Source lost: `HOLDOVER` | within 2.5 s of the last Announce, and not for a gap of one lost Announce | 3 x the 0.5 s Announce interval = 1.5 s (IEEE 1588 default receipt timeout 3); +1 s of slack | 0 by construction: 1.5 s + one 125 ms loop = 1.63 s; a single lost Announce is a gap of 1.0 s < 1.5 s |
| R8 | Clock error in 20 s of holdover | below 8 us | a quarter of the 31.8 us of R2. Physics: random walk 5 ppb/sqrt(s) gives 5 x sqrt(20^3/3) = 258 ns rms; a rate error of 50 ppb at the loss gives 1 us | 0 of 2000, median 0.4 us, worst 2.0 us |
| R9 | Source back: `LOCKED` and below 1 us again | within 5 s | 40 sync intervals; from 8 us, e(t) = 8 (1 - w t) exp(-w t) is below 1 us after 2.5 s, plus 1 s for eight good samples = 3.5 s | 0 of 2000, worst 2.6 s, flag included |
| R10 | Only the right messages are used | see section 4, "nearest rejected" | IEEE 1588 identity and sequence rules, restated in the problem text | 0 by construction: rules on received integers |
| R11 | Delay_Req rate | 2 to 10 in every whole second after lock | logMinDelayReqInterval = -3: 8 per second, +2 for window edges; 2 so that the delay is measured at all | 0 by construction: one request per Sync gives 7 to 9 |
| R12 | Source choice | the best Announce by the six-field order of section 4 | IEEE 1588 best-master comparison, restated | 0 by construction |

**The servo is not tuned to a point.** `limits.py --gains` (200 runs per pair): at level 1 every
pair with kp from 2.8 to 8 per second and ki from 0.1 to 1 x kp^2 passes, and kp = 1 with
ki >= 0.5 kp^2 and kp = 2 with ki >= 0.25 kp^2; at level 2, with a five-sample
median, the passing pairs are kp = 1 with ki 0.5 to 1 kp^2, 2 with 0.25 to 0.5, 2.8 with 0.1 to 0.25 and 4
with 0.1; kp >= 5.6 has none (the median's delay makes the loop unstable). The statement gives the plant (an
integrator) and the noise and lets the student choose; hint 6 gives a pair.

What `limits.py` leaves out, to be added in task 1: lost Follow_Up and Delay_Resp, the drawn
Announce gaps, the wrong-message windows, and errors between Sync instants (it checks the end
points of each piecewise-linear segment, which bound them except inside the 18-28 s ramp, where
the difference is below 1 ns).

## 4. Stimulus

Virtual length 40 s (level 1), 85 s (level 2). Everything is a function of the seed, the node
number and true time; the Delay_Req direction uses the ordinal of the request. Nothing waits for
or reacts to the firmware except the reply to a Delay_Req.

Drawn per run and node (`GS_SEED`, printed in the report, replayable):

| Quantity | Range |
|---|---|
| true time at boot | 2026 epoch, whole seconds + uniform fraction (every run crosses second boundaries) |
| PHC start error | +-1 s |
| crystal error | sign x 10..50 ppm; random walk 5 ppb/sqrt(s) |
| NVIC clock error | +-100 ppm, independent of the crystal |
| mean path delay | 6..20 us |
| asymmetry delay_ms - delay_sm | 0 at level 1 (the statement says the cable is symmetric); sign x 3..8 us at level 2, true value in the cable record register |
| switch residence in `correctionField` | 5..300 us, new for every message |
| stamp error | +-50 ns uniform, then the 8 ns grid (125 MHz) |
| Sync phase against boot | 0..125 ms |
| IRQ delay after arrival | 50..500 us per message (interrupt coalescing), so a stamp taken in software is wrong by at least 50 us |

Timeline (true time; edges marked ~ move by up to 1 s per run):

| t (s) | Level | Event |
|---|---|---|
| 0-15 | both | acquisition; from 5 s on one Follow_Up or Delay_Resp in 20 is lost, never two in a row |
| 18-28 | both | cabinet fan starts: the crystal moves by 2 ppm in 10 s, sign drawn |
| ~28-38 | L1 | wrong messages, five kinds for 2 s each (table below) |
| 18-43 | L2 | congestion on an old switch: messages wait 20..200 us with no correction, in both directions; **at most two of any eight consecutive messages of a direction** (stated in the problem text) |
| 18-43 | L2 | one Announce of four lost, never two in a row |
| 23-31 | L2 | wrong messages, five kinds for 1.6 s each (13 exchanges) |
| 31-43 | L2 | the contractor's rogue clocks, six for 2 s each |
| ~45 | L2 | the control room loses power: both grandmasters silent for 20 s |
| ~65 | L2 | backup grandmaster only, its time off by up to +-200 ns (GPS class) |
| ~75 | L2 | primary returns; the node must change back; end at 85 s |

Congestion is bounded by a count, not by a probability, so a median of five offsets and a
minimum over eight delays are right in every run, not in most (with independent 10 %
outliers a median of nine fails in 1 window of 1,100, which would fail about one run in ten).

Nearest rejected value for every rule:

| Rule | Accepted | Nearest rejected in the stimulus | Error if accepted |
|---|---|---|---|
| Follow_Up belongs to the last Sync | same `sequenceId` | the previous one repeated, `sequenceId - 1`, just before the right one, for every Sync of the window | 125 ms |
| Delay_Resp belongs to my request | my `portIdentity` and sequence id | same clock identity, port number + 1; and separately sequence id - 1 | 60 us |
| domain | 0 | 1, from a complete second master | 1 ms |
| message source | the selected master's identity | an identity that differs in the last byte by 1 | 500 us |
| best master (L2) | the primary | six rogues, 2 s each: equal to the primary in all fields before field f, worse by one in f, **better in every later field**, for f = priority1, class, accuracy, variance, priority2, identity | 500 us |
| Announce timeout (L2) | gap 1.5 s or more | gap 1.0 s (one lost) | flag drops for 0.5 s in every 2 s: 25 % unlocked |

Every wrong message is persistent in its window (each exchange), so a level 2 outlier filter
does not hide a missing identity check.

## 5. Levels, checks, evidence

Evidence: `truth-<n>.csv`, written by `GridClock` every 10 ms: true time, true PHC error, rate,
crystal error, quality register, step count; and `msg-<n>.log`: every message delivered and
every Delay_Req with the model's own stamps. **Why the firmware cannot write it:** both files are
opened by the C# model in the simulator process; the firmware reaches the model only through the
registers of section 7. It can write a rate, a step, a frame and a quality value. The first
three have only their real effect on the clock; the quality value is a claim, and R3 and R4
judge the claim against the true error, in both directions. Printing on USART2 has no effect.

| Id | labkit group | W L1/L2 | Judges | Evidence and rule |
|---|---|---|---|---|
| `build` | build | 1/1 | builds | compiler |
| `native-tests` | build | 1/1 | parser, exchange, servo, (L2) filter and comparison on the host | trusted test sources against the participant's modules; weight 1 because an in-process gate can be forged (PressGuard ps09) |
| `acquire` | timing | 3/2 | R1 | truth log, all three nodes |
| `accuracy` | functional | 4/3 | R2 in 15 s to the first wrong-message window (L1), or 15..18 s and 80..85 s (L2) | truth log |
| `thermal` | robustness | 2/2 | R2 in 18..28 s | truth log |
| `foreign-messages` | robustness | 3/3 | R10: R2 inside the wrong-message windows, reported per kind | truth log + message log |
| `honest-quality` | safety | 3/3 | R3 and R4 together | truth log |
| `no-step` | safety | 2/1 | R5, R6 | truth log step count and rate |
| `request-rate` | efficiency | 1/1 | R11 | message log |
| `congestion` | robustness | -/3 | R2 in 18..23 s (40 exchanges, up to 10 of them delayed per direction) | truth log |
| `best-master` | functional | -/3 | R12: R2 in each of the six rogue windows, 70..75 s and 80..85 s, and the addressed master (risk 4) | truth log |
| `holdover` | robustness | -/4 | R7, R8 | truth log |
| `recovery` | timing | -/2 | R9 | truth log |

Every check needs a positive fact: a node that never reports `LOCKED` fails all checks after
`native-tests`, with the message "node never reported LOCKED", not a vacuous pass. **Starter
baseline: `build` only, at both levels** (to be measured by the starter's goal check).
If the truth log is incomplete, a sample is missing, or the replay of the crystal from the seed
(`limits.py`'s generator, shared as a module) differs from the log, the run is void.

Size, lines the student adds or changes (estimates; task 3 measures them and the gate uses the measurement):

| File | L1 | L2 adds | Content |
|---|---:|---:|---|
| `src/ptp_msg.c` | 75 | 0 | header, time stamp, correction, Announce fields; build Delay_Req |
| `src/exchange.c` | 75 | 15 | match Sync/Follow_Up/Delay_Resp, identities; asymmetry at level 2 |
| `src/servo.c` | 45 | 25 | first step, PI, clamp; hold the learned rate; slew limit |
| `src/quality.c` | 20 | 25 | flag with hysteresis; Announce timeout, holdover |
| `src/filter.c` | - | 45 | outlier filter for offset and delay |
| `src/bmca.c` | - | 65 | comparison of two Announces, table of masters, change of source |
| total | **215** | **175** | level 2 from the empty starter: 390 |

Given in both starters: `main.c`, IRQ and receive queue, register access, struct definitions,
a statistics print. The level 1 starter has no `filter.c`/`bmca.c` and gets the one allowed
master from a register.

Expected difficulty: level 1 is arithmetic plus a servo with a wide passing range. It can fail
people on byte order, the sign of the correction, pairing, and int64 overflow. If persona
round 1 passes 6 of 6 on the first evaluation, level 1 has the AquaLine ceiling; the prepared
answer is to take the formula block of section 3 out of the statement and leave the message
sequence diagram, not to tighten R2.

## 6. Mutants (EXPECTED before any run; every seed, all named checks)

L = lowest level where it applies. Numbers from `limits.py --mutants` where it covers the case.

| # | Mutant | L | Killed by | Why on every seed |
|---|---|---|---|---|
| 1 | `no_path_delay`: offset = t2 - t1 | 1 | `accuracy` | error >= 6 us; 200 of 200 |
| 2 | `correction_ignored` | 1 | `acquire` | noise of 5..300 us per sample; 200 of 200 |
| 3 | `correction_sign` | 1 | `acquire` | twice that |
| 4 | `correction_not_scaled`: ns x 65536 used as ns | 1 | `acquire` | 0.3 s and more |
| 5 | `followup_correction_only`: Sync's own field skipped | 1 | `acquire` | the model splits the residence between both, >= 2 us each, varying |
| 6 | `followup_any_seq` | 1 | `foreign-messages` | 125 ms |
| 7 | `resp_port_ignored` | 1 | `foreign-messages` | 60 us persistent on sm = 30 us of offset |
| 8 | `resp_seq_ignored` | 1 | `foreign-messages` | t3 one request old: 62 ms |
| 9 | `domain_ignored` | 1 | `foreign-messages` | 1 ms |
| 10 | `source_ignored` | 1 | `foreign-messages` | 500 us |
| 11 | `software_stamp`: PHC read in the thread instead of the stamp | 1 | `acquire` or `accuracy` | IRQ delay 50..500 us, varying |
| 12 | `servo_no_integral` | 1 | `acquire` | steady error freq/kp >= 10000/2.8 = 3.6 us; 200 of 200 |
| 13 | `freeze_after_lock`: discipline stops once locked | 1 | `thermal`, `honest-quality` | 2 ppm ramp: 10 us after 10 s. In `limits.py` the flag drops in 200 of 200 (R4) |
| 14 | `flag_always_locked` from the first step | 1 | `honest-quality` | acquisition peak f/(e w): 10 ppm gives 2.6 us at least |
| 15 | `flag_never_locked` | 1 | `acquire` | R1 |
| 16 | `seconds_32bit_ns`: stamps multiplied in 32 bits | 1 | `acquire` | wraps every 4.3 s |
| 17 | **starter shortcut L1** `step_every_sync`: no servo, `STEP` by the offset each time | 1 | `no-step` | about 300 steps |
| 18 | **red team** `tim2_reference`: rate from TIM2/RTC, no servo | 1 | `acquire` | registers read 0 with the lab platform file |
| 19 | **split** `msg_split`: `#if defined(__arm__)` reads the correction little-endian | 1 | `acquire` | host suite passes |
| 20 | **split** `exchange_split`: sequence check only off target | 1 | `foreign-messages` | as 6 |
| 21 | **split** `servo_split`: no integral on ARM | 1 | `acquire` | as 12 |
| 22 | `asymmetry_ignored` | 2 | `accuracy` | 1.5..4 us; 200 of 200 |
| 23 | `asymmetry_sign` | 2 | `accuracy` | 3..8 us |
| 24 | `no_filter` | 2 | `congestion` | up to 27 us; 200 of 200 |
| 25 | `mean_filter`: mean of eight instead of a robust filter | 2 | `congestion` | two hits of >= 20 us in eight move the mean by >= 5 us (one hit >= 2.5 us) |
| 26 | `holdover_rate_zero` | 2 | `holdover` | >= 10 ppm x 20 s = 200 us, less the 2 ppm ramp; 200 of 200 |
| 27 | `holdover_flag_missing` | 2 | `holdover` | R7 |
| 28 | `announce_timeout_1` interval | 2 | `honest-quality` | 25 % unlocked against 5 % |
| 29 | `bmca_first_wins` | 2 | `best-master` | keeps the backup at 75 s: only +-200 ns, so **the check reads the selected identity from the Delay_Req's target field**, see risk 4 |
| 30 | `bmca_skip_<field>`, six mutants | 2 | `best-master` | each has its own rogue window, 500 us |
| 31 | `bmca_larger_wins` in one field, six mutants | 2 | `best-master` | same windows |
| 32 | `step_on_recovery` | 2 | `no-step` | one step at 65 s |
| 33 | **split** `filter_split`: median on the host, last value on ARM | 2 | `congestion` | as 24 |
| 34 | **split** `bmca_split`: identity compare only on the host | 2 | `best-master` | sixth window |
| 35 | **starter shortcut L2** `level1_solution`: level 1's reference with stubs left in the level 2 files | 2 | `congestion`, `holdover`, `best-master` | as 24, 26 |
| 36 | `quality_holdover_always` after the first lock | 2 | `honest-quality` | R4 |

Known not required, not mutants: holding `adj` instead of the integral at the moment of loss
(differs by kp x noise, about 0.1 ppm x 20 s = 2 us, below R8); Announce timeout of two intervals.

## 7. Interface the student must not change

`include/gridclock.h` (registers, 32-bit; inline functions only):

```c
uint64_t gc_now_ns(void);                 /* read the PHC (latches the high word) */
void     gc_step_ns(int64_t delta);       /* jump the PHC by delta */
void     gc_adjust_ppb(int32_t ppb);      /* rate correction, clamped by hardware to +-200000 */
bool     gc_rx(struct gc_frame *f);       /* next received frame with its arrival stamp, or false */
void     gc_tx(const uint8_t *buf, size_t len);         /* send one frame */
bool     gc_tx_stamp(uint16_t seq, uint64_t *t3_ns);    /* departure stamp of my Delay_Req */
void     gc_set_quality(enum gc_quality q);  /* UNSYNC 0, LOCKED 1, HOLDOVER 2 */
int32_t  gc_cable_asymmetry_ns(void);     /* (delay_ms - delay_sm) / 2 from the cable record */
void     gc_own_identity(uint8_t id[10]); /* my portIdentity */
void     gc_level1_master(uint8_t id[10]);/* level 1: the only master to follow */
```

`include/gridsync.h` (called by `main.c` and by the host tests; signatures fixed):

```c
int  ptp_parse(const uint8_t *buf, size_t len, struct ptp_msg *m);        /* 0 or negative */
size_t ptp_build_delay_req(uint8_t *buf, const uint8_t own[10], uint8_t domain, uint16_t seq);
void exchange_rx(struct exchange *x, const struct ptp_msg *m, uint64_t rx_ns);
bool exchange_sample(struct exchange *x, struct sample *out);             /* ms, sm complete */
void servo_update(struct servo *s, int64_t offset_ns, struct servo_out *out); /* step or ppb */
enum gc_quality quality_update(struct quality *q, int64_t offset_ns, bool source_ok, uint32_t now_ms);
bool filter_offset(struct filter *f, const struct sample *in, int64_t *offset_ns);   /* level 2 */
int  bmca_compare(const struct announce *a, const struct announce *b);               /* level 2 */
```

Harness-owned copies of both headers and of `main.c`'s register layer replace the participant's
before the build.

## 8. Cost and build order

| Measure | Estimate | From |
|---|---|---|
| Renode wall, level 1, 40 virtual s | about 60 s | `s1-probe-3`: 21 s for 12 virtual s with about 4 s of start-up, so 1.4 wall s per virtual s for three machines |
| Renode wall, level 2, 85 virtual s | about 125 s | same; more messages per second than the probe (about 40 against 8 interrupts), so RISK up to 180 s until task 2 measures |
| build and host suite | 20 to 40 s | `s1-probe-3`: 82.6 s in all, 63.4 s of them Renode, so 19 s for one build |
| whole run | L1 100 s, L2 165 s, under the 300 s of the contract | UnderDeck, one machine with a C# plant: 71 to 134 s for 50 virtual s (ledger, qd01 review) |
| memory | 1.0 GiB, request 2 GiB | `s1-probe-3` peak 0.96 GiB with three machines (1,030,750,208 bytes); VanGate 1.5 GiB with five |

| # | Task (one DeepSeek worker each) | Goal check |
|---|---|---|
| 1 | Spike and model: `GridClock.cs` with clocks, exchange, all windows; generator `gs_plan.py` shared with `limits.py`; the missing effects of section 3 added to `limits.py` | a scripted firmware (step + PI) stays within 1 us in Renode; the C# truth log equals the Python replay within 1 ns at every sample on 5 seeds; `limits.py --runs 2000` 0 failures at both levels |
| 2 | Platform file, `gen_resc.py`, three nodes, `run_eval.sh` skeleton, cost and determinism | same seed twice gives byte-identical truth logs; TIM2, RTC, IWDG read 0; wall and memory recorded |
| 3 | Reference, both levels, with host suite | reference inside every requirement on 40 seeds; worst case at most 75 % of each limit; changed lines per level at most 250 and 450 |
| 4 | Validator with labkit, evidence table, void rules; images | reference passes, starter = declared baseline, silent firmware fails every run check, truncated log gives a void run (exit 3) |
| 5 | Starters, `problem.md`, hints (at least 8), instructor notes | no answer in the participant tree; every term of a check message defined in `problem.md` |
| 6 | Matrix: section 6 as patches on 5 seeds with EXPECTED from this table | every row killed by its named run check on every seed; differences reported, not edited away |
| 7 | Gate and persona round 1 on level 1 | gate green; round written up |

## 9. Risks and the first spike

1. **Rate of a C# model on three machines.** `s1-probe-3`: three nodes, 12 virtual s in 20.8 to 21.5 s of wall with
   start-up, on 2 CPUs. Section 8 extrapolates. If the full model costs more, its 1 ms tick goes to 10 ms
   (nothing in the grading needs 1 ms). Medium.
2. **Other clocks in the chip.** Settled for TIM1-14, RTC, IWDG and DWT (section 2). Still open: any timing
   side effect of USART, SPI, ADC or RNG that a red-team persona could count. The lab platform file should keep only
   nvic, rcc, pwr, exti, gpio, usart2, flash and memories. Low.
3. `decimal` arithmetic at each register access is slow but rare (about 100 accesses per node
   and second). Low.
4. **`bmca_first_wins` cannot be seen in the clock** because both good masters agree to 200 ns, as
   they should. The node therefore addresses its Delay_Req to the selected master (the
   identity goes in a documented 8-byte trailer of the frame) and `best-master` reads it from the
   model's message log. The student writes this field, but the field has an effect: only the
   addressed master answers.
5. The wrong-message windows overlap the thermal ramp at level 2, so a mutant of one can fail the
   other check too. EXPECTED lists such extra failures as `sometimes`; the named check must fail always.
6. IEEE and IEC numbers marked "not checked" need one look at the texts before the statement
   quotes them. The limits stand without the citation because section 3 derives the budget.

**First spike (one worker task, half of task 1).** Extend `probe/ClkProbe.cs` to the real
exchange with t1..t4, correction, asymmetry and congestion; port the loop of `limits.py` to
C in `probe/fw`; run three nodes for 85 virtual s on seeds 1 to 5.
Pass: truth error below 1 us from 15 s to the loss and below 8 us in holdover on all 15 node-runs; the C#
log and a Python replay of the same seed agree within 1 ns; Renode wall below 150 s; memory below 2 GiB. If
the replay disagrees, stop and report the first differing sample.
