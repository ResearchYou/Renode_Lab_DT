# Run time: what a run waits for

Two settings decide how long a run takes and how many fit on the cluster. Neither changed a byte of
the evidence files of the ten scenarios' references (lane R1, 25 December, Renode 1.16.1, one seed or
phase each, compared by hash; console logs apart from host time stamps, temporary names and line order).

## 1. How Renode is started: one CPU or two

With `--console` and stdin at end of file, Renode uses up to a second CPU and its memory grows (about
15 MB per second, LEDGER, 23 December). With `--plain` and stdin held open it needs one CPU and stays
below 1.1 GiB in all one-CPU runs below. GhostTag, whose machines run in parallel, still uses 1.9 CPUs.

Since labkit 1.6.0 `run_renode` and `python3 -P -m labkit.resc run` do both by themselves. On 1.5.0 a caller
has to ask: `args=(*RENODE_ARGS, "--plain"), hold_stdin=True`, or `--plain` on the command line.

Use both or neither: `hold_stdin` without `--plain` was slow (QuakeNet 453 s, with it 213 s; its
`run_station.sh`).
Then ask for `--cpu 1`, and for memory by `memory_peak_bytes`. Rows per hour are computed for a quota
of 16 CPUs and 22 GiB, not measured on a full cluster:

| Scenario (image) | As shipped: CPUs, run | Held stdin or already so: CPUs, run, peak | Rows per hour |
|---|---|---|---|
| UnderDeck (qd07), hold lifted too | 2, 133 s | 1, 93 s, 0.77 GiB | 217 to 619 |
| YubiKey (yk13) | 2, 48 s | 1, 41 s, 0.73 GiB | 600 to 1405 |
| HALO (hc13-l1) | 2, 115 s | 1, 153 s, 0.74 GiB | 250 to 376 |
| VanGate (vg04-l2), hold lifted too | 2, 107 s | 1, 138 s, 0.90 GiB | 269 to 417 |
| VoltChain (bms11), hold lifted too | 2, 252 s | 1, 331 s, 0.88 GiB | 86 to 174 |
| PressGuard (ps10), hold lifted too | 2, 416 s | 1, 470 s, 0.92 GiB | 61 to 123 |
| GhostTag (gt20) | 2, 221 s | 2, 165 s; 1 CPU not run | 114 to 175 |
| AquaLine (aql17), starts so already | 2, 197 s | 1, 211 s, 1.04 GiB | 128 to 256 |
| QuakeNet (qn07), starts so already | 2, 268 s | 1, 277 s, 0.98 GiB | 107 to 195 |
| SkyPatch (a70d9ce), starts so already | 2, 272 s | 1, 282 s, 0.96 GiB | 106 to 204 |

The PressGuard run on one CPU used a later reference than its image and failed two checks for that; it
stands here for its time only. Its evidence was compared in a pair on two CPUs with the right tree.

`--cpu 4` instead of 2 took 0 to 10 % off a run (`aql14`, `ps10`, `qd06`): fewer rows per hour. `cpu_throttled_usec` adds up
over the CPUs of the node; it is not a share of the wall time.

## 2. The hold to real time

While a CPU idles in WFI, and at the end of each time slice, Renode sleeps until the host's clock has
caught up with virtual time (`BaseCPU.CpuThreadBodyInner`). It compares totals since the start, so a
simulation that has been slower than real time so far never sleeps, and lifting the hold gains nothing.

    script.mach_create(...)            # all machines first
    script.lift_realtime_hold()        # emulation SetGlobalAdvanceImmediately true
    script.run_for(50)

The flag goes to the machines that exist at that moment; `run_for` refuses a machine created later.

| Scenario | Wall s per virtual s | Lift the hold? | Evidence with the hold lifted |
|---|---|---|---|
| UnderDeck | 1.1 | yes: 134 s to 86 s a run | identical, two flights |
| SkyPatch | 2.1 | may: 219 s to 206 s in one pair, may be noise | identical, with power cuts and flash dumps |
| VanGate, PressGuard | 2.9, 3.7 | no need, not measured apart from the start mode | identical |
| VoltChain, AquaLine | 4.8, 5.1 | no need; AquaLine's faster run lies within the drift of the node | identical |
| QuakeNet, HALO, YubiKey, GhostTag | 5.8, 7.6, 16, 20 | no gain | identical |

No scenario is known that must not use it. A new scenario may use it after one pair of runs with the same
seed gave the same evidence files.

## 3. What the other commands do to determinism

| Command | Effect | Determinism |
|---|---|---|
| `SetGlobalAdvanceImmediately true` | no sleeping, on the master and every existing machine | removes a dependency: a sleep that is interrupted skips as many instructions as the host slept |
| `SetAdvanceImmediately true` | master clock only (or, after `mach set`, `machine SetAdvanceImmediately`, that machine only) | the CPUs read their machine's flag, so the `emulation` form alone lifts nothing |
| `SetGlobalQuantum` | virtual time between two synchronisations | changes when one machine sees another: it is part of the scenario, never a speed knob |
| `SetGlobalSerialExecution true` | machines run one after the other in each quantum | needed: without it the order inside a quantum depends on the host's threads |

These statements come from the source of 1.16.1 (`MonitorTimeExtensions`, `TimeSourceBase`,
`SlaveTimeSource`, `BaseCPU`). All `SetGlobal...` commands reach only existing machines: GhostTag sets
10 us before `mach create`, so its master clock has 10 us and its machines Renode's default of 100 us.
With 100 us for both its Renode time fell from 111 s to 23 s, but the gateway logs changed (54 rogue
packets instead of 56, same verdict). That is another simulation: it needs its own mutant matrix.
GhostTag also has no serial execution. Its gateway logs and journal dumps were equal in four runs, the
line order of `renode.log` was not.

**A hook must not call `ReadBytes` on another machine while the emulation runs** (measured 25 December,
SkyPatch). Its witness, a Python hook on the gateway's UART, read a station's journal and a 128 KiB slot
with `sysbus.ReadBytes` at every GET. With serial execution set, two equal runs still differed: a frame
reached the gateway one quantum later in one of them, first at 14.75 s, in one pod as well as across two.
The same reads done word by word (`ReadDoubleWord`) gave four runs with byte-identical logs, the same
witness lines, and 270 s a run instead of 391 s (`~/lab-reports/20261225/sp-witness-probe/`). Why
`ReadBytes` does this is not read from Renode's source; the measurement is the evidence. `ReadBytes` in a
hook on the machine's own bus, or after the run has ended, has shown no such effect (GhostTag, YubiKey,
GaraVoce and QuakeNet use it and pass the pair test).

## 4. Trusted firmware: build it once, in the image

A Zephyr build costs about 31 s on one CPU. `labkit.prebuilt` ([README](README.md)) moves the
trusted ones into the image build. Measured on VoltChain (`bms11`, one CPU, one pod, phase 0, stdin
held and the real-time hold left on in both modes; `~/lab-runs/r1w3/r1w-vc`):

| | Built in the run | Taken from the image |
|---|---|---|
| `cmu` + `pdu` | 32.0 + 31.6 s | below 0.1 s each (one `take`: 78 ms) |
| Renode | 230.5 s | 248.8 s |
| Whole run | 327.8 s | 281.5 s |

Both ELFs, the six node logs and the 15 checks were identical, and the node logs equal the archived `bms11/p0`.
The builds save 63 s; the run got only 46 s shorter because Renode was 18 s slower in the second mode, on the
same firmware: that is the node, not the helper. `take` refused a changed header and another define with exit
code 3 (a void run, never a verdict), and uid 65534 could neither write nor delete the stored ELF. The helper
was put into the pod for this; no image has it built in yet.

**`ccache` does not do this job.** Every compile was "uncacheable" because Zephyr passes `-specs=picolibc.specs`, a bare
name that `ccache` 4.9.1 looks for in the current directory and does not find. With
`CCACHE_IGNOREOPTIONS="-specs=picolibc.specs"` the 122 compiles of `hello_world` hit, with the same ELF, but
the build only went from 28 s to 20 s, and filling the cache took 41 s: CMake and linking remain. Ignoring the
option is safe only while the toolchain is fixed, as in an image. For trusted ELFs use `prebuilt`; for the
participant's build it is not adopted.

## 5. What each owner must change in its next tag

From the runs above, on the images of section 1. "Start line" was read on 25 December from the branch in
`~/lab-audit` (SkyPatch: `skypatch/recovered`); those newer images were not timed. `--mem` is the measured
peak plus a margin of my choice. Seconds are for one CPU.

| Scenario | Start line | `--cpu` | `--mem` | Lift the hold | Trusted ELF |
|---|---|---|---|---|---|
| UnderDeck | base 1.6.0, no code change (`evaluate.py` uses the default) | 1 | 1Gi | yes, done in `gen_resc.py` | none |
| YubiKey | base 1.6.0, no code change; its judge reads `console.log`, so run the pair | 1 | 1Gi | no | none |
| HALO | done | 1 | 1Gi | no | bus controller, 32 s: first make `HALO_PHASE_US` a word in flash, it is compiled in and drawn per run |
| VanGate | done | 1 | 1280Mi | no | done |
| VoltChain | done | 1 | 1280Mi | no | `cmu` and `pdu`, 63 s: `prebuilt` instead of `build_trusted` |
| PressGuard | done | 1 | 1280Mi | no | done |
| GhostTag | done | 2; 1 not run | not measured | no | gateway, one ELF per sector and tag count; time not measured |
| AquaLine | done | 1 | 1500Mi | no | `field_node`, 31 s: `prebuilt` |
| QuakeNet | done | 1 | 1500Mi | no | done |
| SkyPatch | done | 1 | 1280Mi | not needed; 12 s in one pair, may be noise | done, by its own `trusted_cache.py` |

"Done" start lines keep working on 1.6.0. PinVault and GaraVoce have it too; GridSync calls `run_renode`
with its default and gets the new start with the new base. None of the three was measured here.

## 6. The output limit (labkit 1.6.1)

Firmware that writes to a register the chip does not have gets one warning line per access. HALO's `hc20` pod was
killed that way: any participant could turn a run into a dead container. `run_renode` now stops Renode when
its log and the files it holds open for writing have grown by more than 64 MiB together, looking ten times a
second. The files stay as they are, the exit code is 153, and `completion.judge` names the largest file and
counts it as the firmware's doing: `run-completes` fails, the run is not void.

What a scenario does to adopt it:

1. Take the kit with its **next tag**, not before: the kit is part of the base image. The base is
   `renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.1` (built 25 December from hub 632da53, digest
   `sha256:22ad84f00a77…`; self-test 13 rows, none failed; GaraVoce's gv04 tree rebuilt on it leaves the same
   `dac.s16` and `events.log` as on `kit1.6.0`). Nothing changes for an image on `kit1.6.0`.
2. Start Renode through `run_renode` or `labkit.resc run`, and judge the end with `completion.judge`. Nothing else.
3. Set `output_limit_mib=` (`--output-limit`) only if the reference writes more than about 15 MiB. The most
   found in the archive is 8 MiB for one file of a normal run (GhostTag's `renode.log`), and 40 MiB for a mutant
   (VanGate's `ends_early`): owners of such a mutant should look at its row again.
4. Name in `outputs=` (`--output FILE`) a log that a python hook opens and closes for every line (YubiKey's
   `flash_cr.log`): Renode does not keep it open, so it is not seen otherwise.
5. Add a red-team row that floods, like HALO's `log_flood`, expected to fail `run-completes`.

Measured on Renode with a bare write loop, one CPU, budget 150 s (`~/lab-runs/r1w4/r1-flood`, `r1-flood2`):

| Loop | Ended by | After | Log |
|---|---|---|---|
| two addresses nobody has, in turn | output limit | 19 s | 64.4 MiB, pod peak 636 MiB |
| two unknown offsets of a USART, in turn | output limit | 21 s | 64.2 MiB, pod peak 650 MiB |
| one such address or offset | processor budget | 152 s | 0.15 MiB: Renode joins equal lines that follow each other |
| a UART that prints without a pause | processor budget | 153 s | 33 MiB in the UART's file |

So a flood row must alternate two accesses. A scenario that sends Renode's log to the console and to a `logFile`
has each line counted twice.

## 7. Python hooks: no leak, but a memory swing of 150 MB

One write loop on a timer register, one CPU, memory of Renode (`RssAnon`) every 5 s
(`~/lab-runs/r1w4/r1-marker`, `r1-end`):

| Hook on the register | Writes in 75 s | Memory after 15 s |
|---|---|---|
| none | 3.0 million | 526 to 528 MB |
| python `pass` | 2.6 million | 527 to 528 MB |
| python: open, append, close for each write | 0.8 million | **530 to 683 MB, up and down** |
| python: one file kept open in `sys`, `flush` | 1.7 million | 532 to 534 MB |
| C# delegate writing to a `StreamWriter` | 2.6 million | 596 to 598 MB |

Over 200 s and 2.6 million writes the third one still swings between 531 and 684 MB, with peaks of 681 MB at 10 s and
684 MB at 110 s: garbage that is collected late, not a leak. YubiKey's 2.2 MB/s at level 3 was computed from two
samples, 619 and 758 MB, a difference within that swing; its own hook was not run for longer here.

A scenario that logs a register often should keep the file open; the hook is then also twice as fast:

    import sys; f = getattr(sys, 'reglog', None) or open('/tmp/run/reg.log', 'a'); sys.reglog = f
    f.write(str(offset) + ' ' + str(value) + chr(10)); f.flush()

(one line in the script, joined by `;`). Close or flush every file a python command opens: a line written with
`open(p, 'a').write(...)` alone was never on the disk when Renode ended. With the open-append-close
hook, leave 200 MB above the peak of a short run.

## 8. The end marker is a file

`echo` prints one character at a time (`ConsoleIOSource.Write(byte)`) and the logger thread writes whole lines to the same
console. Of 6000 echo lines beside log lines, 60 were torn (1 %; `r1-marker`). With a thread that logs all the time,
the marker was torn in 35 of 40 runs, and the file proved the end in all 40 (`r1-flood2`). So `Resc.finish()` also
has the monitor write the marker and the virtual time to a file whose name only `run_renode` knows, in a directory with
mode 0700, removed after the run. Firmware cannot imitate it: it is emulated code without any path to a file the script
did not attach to a peripheral, and the marker's random word is in no place it can read. Text it prints to a UART
reaches the console only, where the random word is missing as well. The console line still counts, as a second witness.

## 9. Ethernet between machines (spike `eth02`, 25 December)

Measured on `stm32f746g_disco`, Zephyr 4.4.1, Renode 1.16.1, two and three machines on one `Switch`
(`factory/spikes/eth-probe/` on branch `dev/eth-spike`, report `~/lab-reports/20261225/eth02.md`). Not yet a
part of any scenario; a scenario that uses it measures again.

- **The link.** The board's MDIO PHY never reports a link on this model. With Zephyr's fixed link
  (`compatible = "ethernet-phy-fixed-link"` on `&eth_phy`) the interface is up at once. The STM32 entropy driver
  needs `CONFIG_TEST_RANDOM_GENERATOR=y`.
- **The quantum is at most one system tick.** At 100 and 500 us the firmware's uptime agrees with master time.
  At 1 ms the machine created first runs at half speed, at 2 ms at a quarter; swapping the order of creation moves
  the fault to the other machine.
- **Latency is the quantum's.** A TCP round trip takes about two quanta (205 us at 100 us, 1635 us at 1 ms). No
  link speed is modelled, so a check must not judge latency finer than a few quanta.
- **Repeatable.** UART logs and every frame at the switch, with master timestamps, were equal in two runs of one
  pod and across pods and builds (one node tried).
- **Evidence.** A Python hook on `switch.FrameProcessed` sees every frame that enters the switch once
  (`FrameTransmitted` fires once per delivery, so broadcasts twice). It reads no other machine's memory, which
  section 3 forbids for a hook.
- **Cost.** 30 virtual seconds: 35.5 s of wall and 689 MiB for two machines, 66.2 s and 726 MiB for three.
- **Not known.** The MAC model ignores the receive poll demand register, so recovery from a full receive ring is
  untested: no grading under a broadcast flood before it is.

## 10. Pace marks: a sliced run (labkit 1.7.0, spikes of 29 December)

A run stopped at its processor budget is the firmware's below half of the plan and void from there on
(`completion.judge`). The time comes from a trusted log's stamps. ColdGate, GaraVoce, TideMark level 1,
TimeCage level 1 and YubiKey have no such line, or lose it when the firmware is silent, so the kit knew no
time and blamed the firmware every time. With marks the script itself notes the virtual time: the run is
cut into N `RunFor` slices and the monitor writes a line to the proof file between them.

Measured on the cluster, reference trees, images that differ from the flown ones only in the kit:

- **Cuts lie on whole quanta.** ColdGate (four machines, quantum 100 us, serial execution), `cg16spike`:
  32.5 s in 33 equal slices, off the quantum, changed all five trusted logs (208 of 217 lines of
  `scada.log`). With the kit's cuts on whole quanta, `cg16spike2`: 33, 10 and 7 slices, two seeds, both
  levels: 30 of 30 files byte-identical to the whole run, and a sliced run flown twice 10 of 10.
- **A script that set no quantum.** GaraVoce (one machine), `gv05spike`: setting 100 us changes nothing
  (six files, both levels), and the whole rows equal the rows flown on `gv04`.
- **One machine, sliced.** GaraVoce with 7, 8 and 20 slices, both levels: 17 of 18 files byte-identical to
  the whole run. The one that differs, `events.log` at level 1 with 8 slices, has 2 of 3001 lines in which a
  latency reads 0.125 us more (two instructions at 16 MIPS); each is the first `DONE` line after a cut, and
  the five other cuts left no trace. The sliced run repeats itself byte for byte. The cause is not found.
- **Verdicts.** Equal to the whole run, check for check and detail for detail, in all 26 rows.
- **Cost.** Inside the spread between two equal rows (ColdGate level 1: 98.6 s whole, 101.4 and 102.8 s
  sliced; the flight before had 105.7, 105.5 and 101.4 s).

What a scenario does to adopt it:

1. Take the base `...-kit1.8.0` with its next tag (1.7.1: a user number of its own in every container; 1.7.2: the README; 1.8.0: a CPU abort
   ends the run and names the machine: say with `participants=` which machines are the participant's when there are several).
2. Have the script set its quantum (`Resc.quantum`), then `run_for(seconds, marks=N)`. A script written by
   hand takes the lines from `labkit.resc.paced_run` with one `mark_token()` for the whole script, and
   writes `pace_mark(token)` itself after a run that is not the last.
3. Take an even N, so that one mark lies on half of the plan: a mark says "this far at least", and with
   seven slices a run stopped at 0.55 of its plan reads 0.43 and is blamed on the firmware.
4. Hand `run_renode`'s record to `completion.judge` as it is; `reached_seconds` is in it.
5. A sliced image is its own reference. Fly its pair and its matrix anew and compare verdicts with the
   last image; do not expect evidence with times finer than a microsecond to be byte-identical to an
   image that ran whole.
6. Keep a test that a complete run in which the firmware stays silent is complete (ColdGate's
   `silent` rows: a stamp taken from a client's log was rejected because that line is missing there).

**Busy shares (1.9.0, probe of 31 December, `factory/spikes/busy-probe/`).** Between two `RunFor` slices a
python line in the monitor reads `ExecutedInstructions` and `PerformanceInMips` of a named machine's cpu
(`[x for x in e.Machines if x.ToString()=='c0'][0]`, `list(m.SystemBus.GetCPUs())[0]`, `f.close()`
required). On `renode-lab/undaverde:uv18-l1` (4 machines, mips 100) two reference runs gave equal integers
at every one of 10 marks; busy was 0.013129 at 3 s and 0.012833 at 30 s (c0) and the trusted logs were
byte-identical with and without the lines. The `spin` mutant read 300000000 instructions (busy 1.000000)
at 3 s, 1.2e9 at 12 s. With the limit at 0.6 UndaVerde's grader stops `spin` at the first mark
(6 s of 60, 65 s of wall time instead of 222 s at the budget) and passes the reference as before. `machine Reset` sets
the count to 0; the kit adds what was executed before.

## 11. Where Renode's STM32F4 is not the board (measured to 31 December)

Four things in `platforms/cpus/stm32f4.repl` of 1.16.1 that a new machine script has to put right or allow for:

| Renode has | The board (STM32F407 under Zephyr) | What it did | In the machine script |
|---|---|---|---|
| memory full of zeroes at 0x60000000 (`fsmcBank1`), 0x1FFF0000 and 0x1FFFC400 (`rom1`, `rom2`) | nothing at the first, the vendor's boot ROM and the option bytes at the others | a jump through a pointer never set ran on through zeroes until the budget ended | `sysbus Unregister` for each |
| 256 KiB of SRAM at 0x20000000 | 128 KiB | state kept at 0x20020000 outlived a reset that filled 128: a red-team firmware passed all 32 checks of YubiKey level 3 | `ram_fill` of 1.7.2 or later, or a fill of the whole 256 |
| every timer at 10 MHz | 84 MHz on APB1, 168 MHz on APB2 (timers 1, 8 to 11) | a prescaler that is right on the board gives a tick 8.4 or 16.8 times too long | `sysbus.timerN Frequency HZ` |
| an update every `ARR` ticks, a prescaler that holds at once | `ARR + 1`; from the next update on | a period one tick short; a prescaler set without `EGR.UG` works here only | nothing: allow one tick, and let the reference write `EGR.UG` |

**An interrupt that falls together with another timer's** (in practice the system tick) is served at the end of the running quantum, not at
once. SlideStage, ten seconds of pulses at 1900 a second on two axes, 38 000 in all, latest pulse and wall time of the heaviest run:

| Quantum | Latest pulse | Wall |
|---:|---:|---:|
| 100 us | 90 us, six pulses late | 27 s |
| 50 us | 41 us | 33 s |
| 20 us | 16 us | 39 s |
| 10 us | under 12 us | 55 s |

A limit on single edges near the quantum blames a correct firmware. Choose the quantum below a fifth of the narrowest such limit; Renode's
default is 100 us.
