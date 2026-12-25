# Ethernet TCP probe (Renode 1.16.1 `Network.SynopsysEthernetMAC`, Zephyr 4.4.1 `stm32f746g_disco`)

Feasibility spike for roadmap row 7 (Modbus TCP to RTU gateway): can two Zephyr 4.4.1 nodes
talk TCP over Ethernet on one Renode switch?

- Board: `stm32f746g_disco` (Zephyr 4.4.1, `CONFIG_ETH_STM32_HAL=y`), Renode CPU file
  `/opt/renode/platforms/cpus/stm32f746.repl` (`ethernet: Network.SynopsysEthernetMAC @ 0x40028000`).
- Platform: stock `/opt/renode/platforms/boards/stm32f7_discovery-bb.repl`, and a probe copy
  `platform/stm32f7_discovery-bb.repl` adding `BasicStatus: 0x62A4` to the PHY.
- No Zephyr/Renode upstream file is changed. Needed Kconfig addition:
  `CONFIG_TEST_RANDOM_GENERATOR=y` (Zephyr 4.4.1 TCP links `z_impl_sys_rand_get`; without a
  generator the link fails with `undefined reference to z_impl_sys_rand_get`). No platform
  file change was needed for the MAC model itself.

Firmware: `node/` (roles compiled in: server 10.0.0.2:502 TCP echo, client 10.0.0.1 sends 1000
12-byte requests every 20 ms of virtual time and checks each echo, noise 10.0.0.3 sends 60-byte
UDP broadcast every 5 ms). `runner.py` generates a `labkit.resc.Resc` script, a switch, connectors
and `RunFor`; `build.sh` builds roles; `run_final.sh`/`run_fixed.sh` are one-pod drivers.
`fixed_setup.py` tries a `ethernet-phy-fixed-link` DTS overlay.

## Result: not yet feasible with the tested configuration; link/TCP not reached

Measured with runs `eth01-dev1`, `eth01-dev2`, `eth01-dbg1`, `eth01-all`, `eth01-final`
(image `renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.0`, `--cpu 1 --mem 2Gi`):

1. **Build** (`eth01-dev2`, `eth01-final`): `stm32f746g_disco` builds the three roles with
   `CONFIG_TEST_RANDOM_GENERATOR=y` (server 2245604 B, client 2261372 B, noise 2244452 B).
   Without it the link fails: `undefined reference to z_impl_sys_rand_get` (net_if.c,
   net_context.c, tcp.c, eth_stm32_hal_common.c).
2. **PHY link / interface** (`eth01-dbg1`, `eth01-all`): after boot, Zephyr's Ethernet driver
   continuously reads `SynopsysEthernetMAC` offset `0x38` which Renode 1.16.1 does not implement
   (`[WARNING] server/ethernet: Unhandled read from offset 0x38.`): 1381 warning lines in a
   1.6 s run. `net_if_up()` returns `-120` (`-EALREADY` in Zephyr's minimal libc) because
   `NET_IF_UP` is set but `NET_IF_RUNNING` (carrier) is never set: `SERVER NET pre up=0`,
   `SERVER NET ready ... up=0`. No `CLIENT connected`, no ARP, no TCP handshake.
3. **Speed while spinning**: ~25-30 wall CPU s per virtual second per machine (WORKERS rule 6):
   a 1.6 s virtual smoke run hit the 30 s CPU budget with the firmware at t=59.5 ms;
   `eth01-two` (three 30 s variants) hit the 1800 s pod timeout.
4. **Fixed-link attempt** (`eth01-final`): the generated overlay was not applied because
   `build.sh` had `-DEXTRA_DTC_=` instead of `-DEXTRA_DTC_OVERLAY_FILE=` (fixed in the final
   commit, not rerun: run cap 10 reached). So fixed-link PHY remains untested.
5. **Capture**: `probe_capture.sh` (Renode monitor `python` hook and binary string search) was not
   reached because the smoke check exited first; no frames captured.

Runs: `eth01-inspect`, `eth01-inspect2`, `eth01-zsrc`, `eth01-zsrc2` (image/source inspection),
`eth01-dev1` (Kconfig), `eth01-dev2` (link), `eth01-dbg1` (1 s two-node, cpu budget),
`eth01-two` (pod timeout, no logs collected), `eth01-all` (smoke fail), `eth01-final` (smoke fail).
