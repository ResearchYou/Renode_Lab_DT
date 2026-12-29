# PressGuard Renode scripts

The Renode `.resc` scripts are generated at run time, not kept in this directory:
`trusted/tools/run_segments.sh` writes the segment P and E scripts with
`trusted/tools/gen_resc_hmi.py` and the segment N script with `trusted/tools/gen_resc_net.py`
into `$PG_WORK/<segment>/dump/` (default `/tmp/pg/P/dump/hmi.resc`, `/tmp/pg/N/dump/net.resc`,
`/tmp/pg/E/dump/e.resc`). Each script creates the STM32F4 Discovery machines n0 (channel A),
n1 (channel B), n2 (plant), n3 (network, segment N only) and n4 (HMI, segments P and N),
loads the ELFs from `$PG_WORK/apps/*/build/zephyr/zephyr.elf`, wires the UART hubs
(`plantnet`, `cellnet`, `cellnet_b`, `hminet`, `crosslink`, `crosslink_b`; two stations each), writes the role words and plan tables, and runs the
segment for its virtual time. They are not trusted by the harness and are regenerated on
every run, so editing files here cannot change grading.
