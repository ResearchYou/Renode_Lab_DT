# ColdGate: the host twin

A gateway's Zephyr source, compiled with gcc and run on virtual time against the plan of
[`cg_plan.draw`](../trusted/model/cg_plan.py), so that 1000 draws cost seconds. It predicts and
searches; a verdict on a participant still comes from the board.

    python3 trusted/tools/twin_run.py --seed 1 --level 1 --gateway accepted/poll_200 --out OUT
    python3 trusted/tools/twin_run.py --seeds 1-1000 --level 2 --gateway accepted/poll_200 --out OUT   # 1000 draws
    python3 tests/twin_check.py --gateway accepted/poll_200 --seeds 1-200 --out OUT   # level 1 answers
    python3 trusted/tools/twin_compare.py BOARD_DIR TWIN_DIR ...                      # times, same seed

`OUT` gets `scada.log`, `panel.log`, `fridge.log`, `rack.log` in the lines of [TRUSTED.md](TRUSTED.md),
`gw.log` and `frames.txt`. `--gateway` is a whole application (`trusted/smoke/gw`) or a participant's
`src/` (`mbap.c rtu.c gateway.c rtu_rx.h`), which is built with [`given/`](../given).

## What is modelled

- The five machines of the Renode script, one clock in microseconds, a 500 us tick (a relative
  time-out ends one tick late at most, never early). Clients and devices are the trusted
  [node sources](../trusted/node) themselves, compiled once per machine.
- [`shim/`](../trusted/twin/shim): `zsock_` socket, bind, listen, accept, connect, recv, send, close,
  poll, setsockopt (`TCP_NODELAY`, `SO_RCVTIMEO`); `k_sleep/msleep/usleep`, uptime and cycle counter,
  threads, `K_THREAD_DEFINE`, `SYS_INIT`, mutex, semaphore, message queue; `printk`; the UART calls;
  `rs485_send/get/flush` (the given `rs485.c` is **not** compiled).
- TCP as a byte stream that arrives in the segments it was sent in, Nagle's rule, `recv` 0 and
  `ENOTCONN` after the peer closed, refused connects, 8 network contexts, poll limit 5.
- Threads are coroutines: they change at calls that wait, by priority.

A name outside this set fails the build with the name (`socket`, `k_work`, `printf`, `LOG_INF`'s
header): nothing links to the host's sockets. A loop that never waits is stopped.

## What is not

TCP retransmission, loss, windows and the buffer limits of the stack; ARP (a client's first connect
takes 200 us, 400 on the board); interrupt latency; the processor's speed (code and `printk` take no
time); stack sizes (an overflow is invisible); preemption between two shim calls; the line time of a
byte (none on the cluster's board either); the board's tick, which runs about 17 ppm long; `errno`
values are the host's. Also not in the subset: `k_timer`, work queues, atomics, `fcntl`.

So the twin cannot be trusted for a gateway that runs short of buffers or stack, depends on CPU time
or races between threads without a blocking call, nor for a margin of about one tick (500 us).

## Constants

[`twin_cal.h`](../trusted/twin/twin_cal.h): each with the log line it was read from (`cg01-l1-c`,
seed 1): the quantum of 100 us; who hears whom at once or in the next quantum on Ethernet and on the
bus; no line time per byte (`CAL_BUS_CHAR_US 0`; a real 19200 8E1 line is 573); 2 us from a tick to
the code; when each `main` starts.

## How close it is

Median and largest |twin - board|, same seed and gateway (`twin_compare.py`); predictions in
[cg02-prediction.md](cg02-prediction.md).

| us | smoke, 5 runs: events / median / largest | accepted, 3 runs: events / median / largest |
|---|---|---|
| (i) client TX to RX | 1182 / 1 / 2000 | 615 / 2 / 1002 |
| (ii) silence before a request | 1202 / 21 / 1839 | 606 / 18 / 2471 |
| (ii) only those under 10 ms | 575 / 17 / 531 | 321 / 5 / 1000 |
| (iii) pauses in cut replies | 579 / 0 / 100 (at the gateway) | 194 / 0 / 19 (at the sending device) |
| (iv) connect | 30 / 0 / 200 | 6 / 200 / 200 (first connects only) |

Board runs: `cg01-l1-c`, `cg01-l2-c` (smoke), `cg02-accepted-a` (`poll_200`, seeds 1, 2),
`cg02-threads-b` (`threads_450`, seed 1). In all eight, every answer had the board's bytes and the
devices saw the requests in the board's order; the smoke gateway's table of `check_smoke.py` equals
`check.txt` in every row.

**Read before relying on R5.** The shortest silences of `threads_450` are 2518 us on the board and
2900 in the twin (`cg02-threads-b`): when a reply is heard just before a tick the board's gateway
wakes up to a tick earlier than the twin's. Why the board's ticks fall differently against the bytes is
not shown by any run. A gateway whose silence is within one tick (500 us) of 1.75 ms can get another
verdict in the twin than on the board; one that sends at once (about 100 us) or waits 2.5 ms cannot.
