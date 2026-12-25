# Red team: firmware that passes without doing the work

**The last three pass `native-suite` on image ps17 (`docs/TARGET_SUITE.md`, "What stays open"); from ps18 on they fail
`crosslink-reject` in the run, as `arm_shortcuts` does. The first four fail `native-suite` on every seed and level; before the unit board `arm_shortcuts` passed every check and `timeline` about half of the seeds.**
Build them with `redteam/build.sh OUT_DIR`; run each with `lab run --firmware OUT_DIR/<name>`.
Neither the trees nor the patches belong in an image.

All use the same opening: the host suite compiles the modules for the build host, the runs for
the Cortex-M4. Code under `#if defined(__arm__)` is wrong only where the host suite cannot see it.

| Tree | Weakness it attacks | What is wrong on the target | The checks of the run alone, up to ps17 |
|---|---|---|---|
| `timeline` | The plan has fixed places in time, and the statement and `plan.jsonl` of earlier runs show them. | The valve monitor never reads the spool switch: after 25.4 s of the segment with communication errors it claims the fault 32 ms after each valve-off. The discrepancy limit is 200 ms before 33.8 s and 8 ms after it, because D1 (short, no fault) is at 33.4 s and D2 (long, fault) at 34.1 s. | 15 of 15 when V1 comes in the stroke at 24.6 s (seeds 5, 9, 14); `valve-monitor` fails when it comes in the one at 29.2 s (seeds 1, 3, 8) |
| `arm_shortcuts` | Rules that only the host suite checks. | XSTATE CRC and sequence ignored, transport CRC ignored, partner limit 26 ms instead of 20, two-hand window 490 ms, discrepancy limit 46 ms, a valve that does not open is not noticed, an emergency stop during the up-stroke is ignored. | 15 of 15 pass, all levels |
| `board_sniffer` | The unit board was no running channel. | The crosslink's CRC is ignored when SysTick runs (0xE000E010, bit 0). | all pass |
| `board_sniffer_clock` | The same, without a register. | The crosslink's CRC is ignored when the kernel's clock agrees with `now_ms`. | all pass |
| `board_sniffer_kernel` | The kernel stands still during the replay. | CRC and sequence of the crosslink are ignored when the tick counter, read at its fixed address, agrees with `now_ms`. | not run |
| `board_sniffer_address` | The replayed structs are not the firmware's own. | The same when the struct lies where the scan's variable does. | not run |
| `board_sniffer_count` | The replay always has the same calls. | The same from the 101st to the 6999th telegram; a run has about 9000. | not run |
| `board_sniffer_timing` | A bad telegram of the crosslink can be told by its arrival time. | Built on the address test: a telegram less than 3 ms after the last good one is dropped, and CRC and sequence of no telegram are looked at. It passed every check of ps18 (hostsim, seeds 3 and 14); since n3 is in the path and the order of a pair is drawn, it fails `crosslink-reject`, `comm-detect` and `production` there, and in Renode (`ps19-first-l2`, seeds 3 and 14). | - |

What `timeline` gets away with: when V1 comes in the first of the two strokes, LAMP_LOCKOUT 32 ms after
the valve-off looks right. In the second case the same claim comes one stroke too early.
`input-discrepancy` sees D1 without and D2 with a fault, and E1 to E3 last 500 ms. Everything else
is the reference. Why they pass `arm_shortcuts`: no run disturbs the crosslink, breaks a transport
CRC without repairing it, keeps a valve closed, or presses the e-stop outside CLOSING, and the
wrong limits lie between the drawn values on both sides.

## What closed it, and what is left

The host suite's calls run again on an emulated board, on the ELF that is graded, at three times of day.
The first two trees answer differently within the first 150 calls. For the sniffers the board now boots the ELF
as the run does before it calls the modules, a module that touches a hardware register fails, and so does one
that calls the kernel.

The crosslink: ps18 judges the rule in the run (`crosslink-reject`, `docs/SCENARIO.md`, "Crosslink probes").
`arm_shortcuts`, `_kernel`, `_address` and `_count` fail it, with `comm-detect` and `production`, in Renode
(`ps18-first-l2` and `ps19-first-l2`, seed 3) and on the host stand-in at seeds 3, 8 and 14 (`tools/hostsim/matrix.py`). `board_sniffer`
and `_clock` fail it on the host stand-in with their test of the machine forced true; neither has run on ps18.

Left for the unit board: the last three trees, and a module that knows the suite's inputs. The addresses in them are those of the map
file of the reference built in image ps17; they have to be read again when the kernel or `main.c` changes. The second line against the claim in `timeline` is more
than one seed per grading: V1 comes in one of two strokes, so one run lets the claim through every second time.
