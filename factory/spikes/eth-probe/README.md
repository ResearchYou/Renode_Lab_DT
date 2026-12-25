# Ethernet TCP probe (Renode 1.16.1 `Network.SynopsysEthernetMAC`, Zephyr 4.4.1 `stm32f746g_disco`)

Two or three STM32F746G-DISCO Zephyr machines on one Renode `CreateSwitch`:
- `server`: 10.0.0.2/24, MAC 02:00:00:00:00:02, TCP echo server on port 502.
- `client`: 10.0.0.1/24, MAC 02:00:00:00:00:01, one connection, 1000 12-byte requests with a
  counter every 20 ms of virtual time, checks every echo, prints ok/bad/lost and RTT in
  virtual microseconds, one progress line per 100 requests with virtual time.
- `noise` (optional): 10.0.0.3/24, MAC 02:00:00:00:00:03, 60-byte UDP broadcast every 5 ms.

No DHCP, no host network. The Renode platform is the stock
`/opt/renode/platforms/boards/stm32f7_discovery-bb.repl` (includes
`Network.SynopsysEthernetMAC` and `Network.EthernetPhysicalLayer`); no platform file, Zephyr
tree or driver is changed. The only per-role change is a DTS overlay setting
`&mac { local-mac-address = [...] }`, because the STM32 HAL Ethernet driver programs the MAC
address into hardware at init.

```bash
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.0 \
  --firmware factory/spikes/eth-probe --firmware-path /work/p --cpu 1 --mem 2Gi \
  --id eth01-<variant> --out ~/lab-runs/eth01/<variant> --collect /workspace/output \
  --cmd 'bash /work/p/run.sh <variant>'
```

Variants (`runner.py`): `two-a`, `two-b` (same inputs, quantum 100 us, serial execution),
`q1ms` (quantum 1 ms), `noserial`, `noise` (third machine), `disturb` (disconnect client
from switch 500 ms at t=10 s), `short`/`short-dist` (3 s development checks).

## Results

(filled from runs; see report ...)
