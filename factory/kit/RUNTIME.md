# Run time: what a run waits for

Two settings decide how long a run takes and how many fit on the cluster. Neither changed a byte of
the evidence files of the ten scenarios' references (lane R1, 25 December, Renode 1.16.1, one seed or
phase each, compared by hash; console logs apart from host time stamps, temporary names and line order).

## 1. How Renode is started: one CPU or two

With `--console` and stdin at end of file, Renode uses up to a second CPU and its memory grows (about
15 MB per second, LEDGER, 23 December). With `--plain` and stdin held open it needs one CPU and stays
below 1.1 GiB in all one-CPU runs below. GhostTag, whose machines run in parallel, still uses 1.9 CPUs.

    run_renode(resc, log, timeout_s=..., args=(*RENODE_ARGS, "--plain"), hold_stdin=True)
    python3 -P -m labkit.resc run RESC LOG --plain ...      # does both

Use both or neither: `hold_stdin` without `--plain` was slow (QuakeNet 453 s, with it 213 s; its
`run_station.sh`). `run_renode` without these arguments still starts Renode the expensive way.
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
