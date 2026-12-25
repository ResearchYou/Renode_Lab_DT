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
