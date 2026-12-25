# Accepted designs

Right firmware that differs from the reference where the statement leaves room. Each patch applies to `reference/firmware`;
`trusted/tests/run_mutations.sh pack` puts them into every pack and `EXPECTED` has them as `pass`.

## `telegram_one_scan_later`

The `OUTPUT` telegram is made ready between two scans, so it carries what the scan before decided: every valve and lamp command leaves
4 ms later than in the reference. The decision itself still falls in the scan that sees the input ("switches all its valves off in
that scan"), and "your controller share must stay under 20 ms" leaves room for it. A design one more scan later has no
such sentence behind it. The valve monitor's 30 ms begin when the telegram has left: begun at the decision, they latch a false valve
fault after the late `INPUT` of `F11` when the boards' clocks are 2 ms apart.

It presses the limits a command's way to the valve is part of:

| Limit | Reference | This design |
|---|---:|---:|
| controller share, under 20 ms | 10 ms | 13 ms |
| button released to both valves off, 28 ms | 19 ms | 22 ms |
| e-stop to both valves off, 28 ms | 19 ms | 20 ms |
| stuck input to both valves off, 28 ms | 19 ms | 22 ms |
| bad telegram to valve off, 20 ms | 11 ms | 13 ms |
| lost telegram to valve off, 28 ms | 19 ms | 21 ms |
| last valid telegram to valve off, 58 ms | 41 ms | 44 ms |
| partner stopped to valve off, 45 ms | 33 ms | 36 ms |

Largest values: the reference from `docs/margins.json`, this design from 32 simulated runs (`tools/hostsim`, seeds 1, 2, 3, 5, 8, 11, 14, 20, boot
phases 0, 1, 2 and 3.7 ms, all checks pass in all 32). In Renode: not run.
