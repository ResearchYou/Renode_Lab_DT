# mg01 probe: predictions (written before the first run)

Set-up: `stm32f746g_disco` gateway (Ethernet + `usart6` on a UART hub), two `stm32f746g_disco` TCP clients
on the switch, two `stm32f4_disco` devices on the hub, serial execution, 2 kHz tick, Zephyr 4.4.1,
Renode 1.16.1. Fixed 12-byte request and answer; the devices answer 5 ms after a request. Each client
sends 50 requests back to back, then 150 at 340 ms (client 1) or 360 ms (client 2) plus or minus 20 ms.

## P1 (400 pairs, none mixed)
- Quantum 100 us: client 1 ok=200, client 2 ok=200, bad=0, lost=0.
- Quantum 500 us: the same.
- Round trip at 100 us, bus free: 5.5 to 6.5 ms median; with the other client's request on the bus up to about 12 ms.
- Largest gap inside one request frame at a device: 0 us (Renode does not emulate the baud rate).

## P2 (two clients on one server)
- Both connections are accepted and served with the eth probe's `prj.conf` plus the UART options; no further
  network option is needed. I expect the defaults to be `NET_MAX_CONTEXTS=6`, `NET_MAX_CONN=4`, poll limit 3
  (listen socket plus two clients: exactly enough, a third client would not fit).
- With `NET_MAX_CONTEXTS=2` the second client is not served.
- In the burst, at least 40 of the requests of one client reach the switch while the other's is unanswered.
- Two runs of the same seed: all five UART logs and the frame capture equal under `cmp`.

## P3 (60 virtual s, five machines, nothing built in the pod)
- Quantum 100 us: 150 to 300 s wall (my guess 200), processor seconds about the same, peak memory 0.75 to 1.1 GiB.
- Quantum 500 us: 60 to 150 s wall (my guess 100), same memory.
