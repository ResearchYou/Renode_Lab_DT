# StreamGate probe (sg01): a slow TCP client, four designs, two boards

**Verdict: GO WITH LIMITS.** Right designs keep the fast client's largest record gap at
**20.001 ms (D-poll, W-short) and 20.029 ms (D-thread)** over 20 virtual s of a stuck client,
all three start phases; the blocking wrong design (W-block) gives **10.000891 s** (543 of 1025
records). Cost of 30 virtual s on two F746 boards, 1/2/3 clients: **42.38/45.63/49.10
processor s**, 42.88/46.00/49.43 wall s, 596/599/597 MiB peak RSS (limit 150 s). The limit:
W-short has the same fast-client gap as D-poll (20.001 ms), so it needs a slow-client stream
integrity check after the client resumes (Q3); bursts of 8 and more back to back lose frames at the
4-descriptor MAC model, and can change their order (Q6); a `reset` needs a reset macro (Q7); P needs the bigger RX pool
(Q2 note below). Every number is from `~/lab-runs/sg01/`; runs are Renode 1.16.1 + Zephyr 4.4.1
`stm32f746g_disco`, fixed-link, IPv4, quantum 100 us, tick 2000 Hz, serial execution. P plays
two sensors (UDP 48-byte records to S:5000) and all clients (TCP S:502) because a datagram
is one record and a burst of 32 stays 32 frames on the switch.

| Q | Runs | Numbers and quoted lines | Meaning |
|---|---|---|---|
| Q1 | `sg01-poda5` `q1_1c` `q1_2c` `q1_3c` | 30 s D-poll: CPU 42.38 / 45.63 / 49.10 s (meter delta 37.03 / 40.81 / 43.94 s); wall 42.88 / 46.00 / 49.43 s; Renode peak RSS 596.4 / 599.3 / 597.4 MiB; pod peak 963.9 MiB | 49.1 s is 33 % of the 150 s budget; each extra client adds ~3.4 s |
| Q2 | `q4_dpoll_ph0/ph7000/ph13000`, `q8_a/b/c` | 5344 bytes accepted (111x48 + 16) then `TX_SHORT ... ret=16` and `TX_EAGAIN ... accepted_bytes=5344 accepted_calls=112`; 5344 = 1248 read by P app (26 records) + 4096 peer window. S SYN-ACK window 1536; P window 4096. Same 5344 on all 3 phases and repeats (EAGAIN at 2720121/2727121/2733121 us) | Peer window `tcp_rx_window` 4096 (`CONFIG_NET_TCP_MAX_RECV_WINDOW_SIZE=4096`, tcp.c:43-50); S send window 1536 = `(CONFIG_NET_BUF_TX_COUNT 36 * CONFIG_NET_BUF_DATA_SIZE 128)/3` (tcp.c:53-60, send_win_max :2205, cap :3067); `NET_PKT_TX_COUNT=14`, `NET_BUF_TX_COUNT=36` not binding. Numbers are deterministic |
| Q3 | `q4_wshort_ph0`, `q3_resume_dpoll`, `q3_resume_wshort` | Non-blocking `zsock_send` returns **16 of 48** once when the peer window has 16 bytes left, then EAGAIN (tcp.c:3830-3848). Blocking send returns 16, then blocks **10.00098 s** and returns -1 `errno=105` ENOBUFS (`CONFIG_NET_SOCKET_MAX_SEND_WAIT=10000`, Kconfig:79-84, sockets_inet.c:605-640). On resume W-short logs `5002349 P BAD c=1 skip=16` and a bogus `seq=112 tsent=1397183025`; D-poll resumes cleanly | W-short IS different from D-poll, but only a slow client that reads again sees it; with the client never reading, Q4 captures are byte-identical |
| Q4 | `q4_{dpoll,dthread,wblock,wshort}_ph{0,7000,13000}` | Largest fast-client gap (us), 3 phases: D-poll 20001/20001/20001 (1025/1025/1025 records); D-thread 20029/20029/20029 (1025 each); W-short 20001/20001/20001 (1025 each); W-block 10000891/10000891/10000891 (543 each) | Right vs wrong W-block is 500x; 50 ms limit has 60 % margin on 20.03 ms. W-short cannot be told from D-poll by this number |
| Q5 | `q5_vanish3`, `q5_vanish3_ka`, `q5_idle`, `q5_idle_ka`, `q5_pool`, `q5_pool_norm` | Streaming, P link cut at 2 s, C keeps sensors: default 17.804 s = **15.804 s after cut**, `RX_ERR ... errno=116` ETIMEDOUT; keepalive idle=1 intvl=1 cnt=3: 5.982 s = **3.982 s**; idle default never learned in 10 s; idle keepalive 5.203 s = **3.203 s**. Slot freed: CLOSE then ACCEPT gen=2, first record 20 ms after connect. KEEP_DEAD: accepts 6 then P `errno=111` ECONNREFUSED; normal: 16/16 cycles ok | 4.4.1 has `ZSOCK_SO_KEEPALIVE`/`ZSOCK_TCP_KEEPIDLE`/`KEEPINTVL`/`KEEPCNT` (socket.h:926,994,996,998), needs `CONFIG_NET_TCP_KEEPALIVE=y` (Kconfig.tcp:171-175; tcp.c:647-795, probe :2097-2127, restart on any received segment :3259); defaults idle 7200 s, intvl 75 s, cnt 9 (Kconfig.tcp:178-197). Pool is 8 contexts = UDP + listen + 6 clients |
| Q6 | `q6_burst`, `q6_burst_big` | Received at S for bursts 1/4/8/16/32: **1/4/7/13/26** (51/61); lost are 11, 20, 23, 28, 36, 39, 44, 49, 52, 57. Record 59 arrives before 58, which the switch carried in order. P `SBURST ok=1/4/8/16/32 fail=0`; switch capture has 61 UDP frames. Renode log 10x `[ERROR] s/ethernet: DROPPING  - descriptor is used.` (+1 on p). Raising S to `NET_PKT_RX_COUNT=64 NET_BUF_RX_COUNT=256` changed nothing | Dropper is the STM32 Ethernet MAC model's RX descriptor ring (4 descriptors, `ETH_RXBUFNB 4U`, stm32f7xx_hal_conf.h:213; `dma_rx_desc_tab[ETH_RXBUFNB]`, eth_stm32_hal_common.c:53; model ignores poll demand 0x1008); not net buffers. The Renode log does say so. After an overflow the ring hands a frame over late: a check "in order" must not rest on a burst |
| Q7 | `q7_reset2` (macro), `q7_reset` (no macro) | Reset at 6.0 s: S boots again, P old sockets get RST at 6.2123/6.2161 s (`P EOF c=0/1 n=-1 errno=104`), reconnects 6.3127 s, first record 6.320214 s = **320 ms after reset** (20 ms after accept); link back (ACCEPT). Without `macro reset` Renode logs `No action for reset - macro s.reset is not registered.` and nothing happened | Use `macro reset "sysbus LoadELF @<s.elf>; sysbus.nvic Frequency 216000000"` before `machine Reset`; S's own clock restarts, P's continues; old peers need a byte (ping) to get the RST |
| Q8 | `q8_a`, `q8_b` (`sg01-poda5`), `q8_c` (`sg01-podb1`) | D-poll with 3 clients (fast, stuck, close/reconnect) + sensors + 4/8/16 bursts, 10.3 s: `frames.txt` 2631 lines, `s.log` 557 lines, `p.log` 991 lines — all **byte for byte equal** in-pod and across pods | Deterministic across pods with the same firmware source; no wall clock in logs. The review flew podB and podE again with the committed sources: podE's two runs are equal to the byte, podB's Q4 gaps and counts are those above and S's logs equal; P was changed after `podB1`, so its ports, sequence numbers and log stamps (3 us) differ there |

Note on the rig: P with `NET_PKT_RX_COUNT=32/NET_BUF_RX_COUNT=96` starved its own fast client
when one socket stopped reading (fast client stalled at 1.64 s, S timed out at 18.17 s) —
a trusted-board pool artifact. P now has 256/512 RX buffers and a capped 4096-byte window.
`q8_a` vs `q8_b` and all three designs' phase draws repeated exactly.

## What a scenario can build on this
- L1: 48-byte record codec, ring buffer, duplicate filter (host suite); L2: two clients,
  per-client bounded queue and drop policy, reconnect, dead-peer detection.
- Checks read capture + P logs: source record in order/once per healthy client (magic
  0x53475231/seq in TCP payload); fast-client max gap <= 50 ms (ref 20.03 ms, margin 60 %);
  slow-client record validity after resume (catches W-short 16-byte tail loss); fast gap
  catches W-block (10.0009 s vs 50 ms; S TX_ERR errno=105 at 10 s).
- Twin CANNOT tell W-short from D-poll by fast-client gap (both 20.001 ms) or by capture if
  the slow client never resumes; it can tell W-block by gap or S's 10 s send timeout.
- At most 4 sensor frames back to back: the MAC descriptor ring is 4, 8 already lose one and a
  lost frame can be followed by two in the wrong order; 50/s traffic is clean. P needs >=256/512 RX buffers, window capped 4096.
- Dead-peer: default streaming 15.8 s, idle never; keepalive(1/1/3) 3.2-4.0 s (1 s deadline
  needs tuning); pool 8 contexts = UDP + listen + 6 clients; reset needs reset macro.
- Windows 1536/4096 and byte-identical replays are exact; P's RX pool is harness setup.

## Reproduce (clean checkout, worktree `~/lab-wt/stream-probe`, dir `factory/spikes/stream-probe`)

```sh
export TMPDIR=$HOME/lab-scratch/sg01/tmp PYTHONDONTWRITEBYTECODE=1
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.10.0 --firmware . --firmware-path /work/p --cpu 1 --mem 2Gi --timeout 1500 --collect /workspace/output --id sg01-repro-a --out ~/lab-runs/sg01/repro-a --cmd 'cd /work && bash /work/p/pod.sh podA'
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.10.0 --firmware . --firmware-path /work/p --cpu 1 --mem 2Gi --timeout 1500 --collect /workspace/output --id sg01-repro-b --out ~/lab-runs/sg01/repro-b --cmd 'cd /work && bash /work/p/pod.sh podB'
python3 analyze.py diff ~/lab-runs/sg01/repro-a/output/output/q8_a ~/lab-runs/sg01/repro-b/output/output/q8_c
python3 analyze.py summary ~/lab-runs/sg01/repro-a/output/output/q4_dpoll_ph0
```
`run.py` registers the reset macro now, so podB's `q7_reset` resets too. `podA` builds D-poll+P and flies Q1 (3), D-poll Q4 (3 phases) and Q8 twice; `podB` builds
D-thread/W-block/W-short and flies their 9 Q4 runs then Q8 third, Q6, Q5, Q7. Logs stay in
`~/lab-runs/sg01/`; `NOT_EVIDENCE` there says this is a feasibility probe. Firmware:
`fw/s` (`-DSG_DESIGN=0..3`), `fw/p` (plan page at 0x080C0000), `record.h`; `suite.py`,
`run.py`, `analyze.py`, `query_zephyr.sh`, `platform/`, `fixed-link.overlay`.
