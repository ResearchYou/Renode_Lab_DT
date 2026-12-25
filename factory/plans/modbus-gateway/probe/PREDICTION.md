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

## Measured (added after the runs; the predictions above are unchanged)

| | Predicted | Measured | Run |
|---|---|---|---|
| P1, 100 us | ok=200 each, bad=0, lost=0 | ok=200 each, bad=0, lost=0 | `mg01-p12b` |
| P1, 500 us | the same | the same | `mg01-cost-q500` |
| round trip, median, bus free | 5.5 to 6.5 ms | 5.6 ms (7.5 ms at 500 us) | `mg01-p12b` |
| round trip with the other's request on the bus | up to about 12 ms | 95 % 11.0 ms, max 11.3 ms | `mg01-p12b` |
| largest gap inside a request at a device | 0 us | 0 us and 5 us | `mg01-p12b` |
| P2 both served with the default limits | yes; 6 contexts, 4 connections, poll limit 3 | yes; exactly those | `mg01-p12b` |
| P2 with 2 contexts | second client not served | refused (`ECONNREFUSED`); the same with 2 connections; poll limit 2: nobody served (`ENOMEM`) | `mg01-p12b` |
| P2 requests arriving while the other's is open (burst of 50 each) | at least 40 | 49 and 50 | `mg01-p12b` |
| P2 two runs of one seed | equal | all six files equal under `cmp`, also against a third run in another pod | `mg01-p12b`, `mg01-cost-q100` |
| P3, 100 us: wall / processor / peak | 150 to 300 s (200) / same / 0.75 to 1.1 GiB | 125 s / 125 s / 819 MB (0.76 GiB): faster than predicted | `mg01-cost-q100` |
| P3, 500 us: wall | 60 to 150 s (100) | 59 s: faster than predicted | `mg01-cost-q500` |

Also seen: `mg01-p12` halted all five CPUs at boot because the ELF copies were fully stripped.
