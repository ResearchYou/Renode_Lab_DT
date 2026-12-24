# Reference gateway mutants (`-DGW_MUT=<name>`)

The mutated lines are `#ifdef MUT_*` lines in the reference sources (`reference/gw/main.c`,
`gw_e2e.c`, `gw_cluster.c`, `gw_doors.c`); `reference/gw/CMakeLists.txt` maps `GW_MUT` to the
matching `MUT_*=1` compile definition. Nothing else in the reference changes.

| GW_MUT | Changed line | Expected item |
|---|---|---|
| `no_crc` | `gw_e2e.c`: CRC check skipped | `e2e-drop` |
| `no_counter` | `gw_e2e.c`: counter rule skipped | `e2e-drop` |
| `no_dlc_crc_130_1a0` | `main.c`: only 0x101 validated; 0x130/0x1A0 accepted unchecked | `e2e-drop` (F7/F8) |
| `no_timeout` | `gw_cluster.c`: `SpeedValid` always 1 | `timeout` |
| `timeout_never_clears` | `gw_cluster.c`: once timed out, `SpeedValid` never returns | `timeout` |
| `recover_after_one` | `gw_cluster.c`: recovery after one good 0x101 | `timeout` |
| `timeout_50ms` | `gw_cluster.c`: timeout 50 ms instead of 30 ms | `timeout` |
| `forward_all` | `main.c`: every body frame also enqueued to PT | `firewall` |
| `use_body_pt_ids` | `main.c`: 0x101/0x130 accepted from the body bus too | `firewall` |
| `speed_little_endian` | `gw_cluster.c`: DispSpeed stored in wrong byte order | `signal-packing` |
| `speed_truncated_div` | `gw_cluster.c`: speed divided by 100, truncated | `signal-packing` |
| `packi_unsigned` | `gw_cluster.c`: PackI read unsigned in PackPower | `signal-packing` |
| `battlow_on_rounded` | `gw_cluster.c`: BattLow from the rounded SoC | `signal-packing` |
| `brakewarn_never` | `gw_cluster.c`: BrakeWarn always 0 | `signal-packing` |
| `period_60ms` | `main.c`: 0x300 period 60 ms | `cluster-period` |
| `counter_300_stuck` | `main.c`: 0x300 counter never increments | `cluster-period` |
| `doors_30ms_late` | `main.c`: door-change frame queued with 30 ms delay | `door-routing` |
| `doors_no_counter` | `gw_doors.c`: 0x210 counter never increments | `door-routing` |
| `echo_body` | `main.c`: every received 0x310 also sent back on body | `no-flood` |

`GW_PHASE_US=<microseconds>` shifts the start of the 50 ms 0x300 cycle.
