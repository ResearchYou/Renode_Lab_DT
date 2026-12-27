# Ethernet TCP probe (Renode 1.16.1, Zephyr 4.4.1, `stm32f746g_disco`)

Feasibility spike for roadmap row 7 (Modbus TCP to RTU gateway). **Answer: yes.** Two nodes talk
TCP through one Renode switch at about 1 CPU second per virtual second, and replays are identical.

## Needed to make it work

- [`fixed-link.overlay`](fixed-link.overlay): the PHY node becomes `ethernet-phy-fixed-link` with
  `default-speeds`. With the board's MDIO PHY, eth01
  never saw `up=1` before its CPU budget stopped it.
- `CONFIG_TEST_RANDOM_GENERATOR=y`, else TCP fails to link (`z_impl_sys_rand_get`).
- Global quantum **at most one tick** (100 us here). Above that the first machine created loses
  ticks: its uptime ran at half speed at 1 ms and a quarter at 2 ms (`eth02-quantum`).
- `client` keeps its 4000-byte RTT table off the 4096-byte main stack (it faulted, `eth02-a`).

No Zephyr or Renode file is changed. `CONFIG_NET_IPV6=n` keeps the capture to IPv4. All runs used
the platform copy in `platform/`; its PHY node is not read by the fixed-link driver.

## Where the code is (Zephyr 4.4.1, run `eth02-src`)

- MAC offset `0x38` is `MACSR`. It is read once per interrupt, `HAL_ETH_IRQHandler`,
  `stm32f7xx_hal_eth.c:1952`, called by `eth_isr`, `drivers/ethernet/eth_stm32_hal_common.c:94`.
  Renode warns about it and returns 0; that is harmless (one read per interrupt, `eth02-main`).
- Link state: `eth_iface_init` sets carrier off (`eth_stm32_hal_common.c:269`), registers
  `phy_link_state_changed` (`:274`, defined `:230`), then enables the IRQ (`:281`).
- Fixed link: `phy_mii_fixed_link_cb_set` calls back at once with `is_up=true`
  (`drivers/ethernet/phy/phy_fixed_link.c:39-51`), so MDIO is never used.
- MDIO PHY, for comparison: `phy_mii.c` reads `MII_BMSR` (`update_link_state`, `:177`) from
  `monitor_work_handler` (`:327`). Why it did not report a link under Renode was not examined.

## Results

| Run | Case | Echoes ok/bad/lost | RTT us min/median/max | CPU s per virtual s |
|---|---|---|---|---|
| `eth02-main` two-a, two-b | 2 nodes, 30 s | 1000/0/0 | 165/205/265 | 1.2 |
| `eth02-main` noise | plus 60-byte broadcast every 5 ms | 1000/0/0 | 200/200/200 | 2.2 |
| `eth02-main` q1ms | quantum 1 ms | 1000/0/0 | 1555/1635/1715 | 0.6 |
| `eth02-main` disturb | client detached 10.0 to 10.5 s | 1000/0/0 | 165/203/571231 | 1.2 |

Renode alone, 30 virtual s, 1 CPU: 35.5 s and 689 MiB for two machines (`eth02-cost2`), 66.2 s and
726 MiB for three (`eth02-cost3`). These include the capture hook.

Determinism: two-a and two-b gave identical UART logs and all 4010 lines of the frame capture;
`eth02-cost2` and `eth02-cost3`, in other pods from another build, matched two-a and noise byte for
byte. All runs were on one node (`k8s-worker1`).

Disconnection (`eth02-retx`): the request sent at 10.0175 s was retransmitted once while detached
(10.20 to 10.25 s) and again at 10.588 s, which arrived: next echo 88.5 ms after reconnect. 24
requests were more than 100 ms late against the 20 ms schedule; none was lost.

## Capturing frames

A Renode Python hook on the switch, `switch.FrameProcessed += fn`, writes each frame with master
time ([`eth02_run.py`](eth02_run.py), `CAPTURE`). It does not see what a detached MAC sends.
`FrameTransmitted` fires once per delivery instead. A promiscuous trusted machine was not tried.

## Reproduce

From this directory; `lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.0
--firmware . --firmware-path /work/p --cpu 1 --mem 2Gi --collect /workspace/output
--id <id> --out <dir> --cmd 'bash /work/p/<script>'`:

- `eth02_main.sh` (matrix and [analysis](eth02_analyze.py), `--timeout 1500`)
- `eth02_quantum.sh` (clocks per quantum; also writes `fw/<role>.elf`, `--timeout 700`)
- `eth02_cost.sh server,client` and `eth02_retx.sh`: the upload directory is described in
  [`eth02_cost.sh`](eth02_cost.sh).

The other scripts here are eth01's and are superseded.

## Not tested

Bursts that fill the RX descriptors (the model ignores the receive poll demand register,
`0x1008`), IPv6 traffic, other boards, other worker nodes, participant firmware sending raw frames.
