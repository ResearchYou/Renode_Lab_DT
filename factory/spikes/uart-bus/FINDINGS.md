# Findings: six Zephyr STM32F4 machines on a Renode UART hub

Renode 1.16.1, Zephyr 4.4.1, board `stm32f4_disco`, bus on USART3 (19200 8E1 configured),
logs on USART2. Raw data: cluster runs `spike-e2e3` (3 machines, 2-3 virtual s per
experiment, quantum 10/100/1000 us) and `spike-uart-det1` (6 machines, 20 virtual s,
quantum 100 us, `determinism.sh`). The worker (task 03) built the tooling and the first data
set and was stopped at its time limit while debugging a probe; the numbers below were
computed in review from those logs.

## 1. Delivery

Every byte reaches every other machine on the hub, in order, with no self-echo
(`own_byte_puts` = 0 on all nodes). The 0.944 master delivery ratio in the 2-s runs is the
last byte of the last burst cut off by the end of the run, not loss.

## 2. Latency (sender TX log to receiver RX interrupt, virtual time)

| Quantum | Median | Range |
|---|---|---|
| 10 us | 4 us | -6..9 us |
| 100 us | 4 us | -27..43 us |
| 1000 us | 426 us | 102..464 us |

Negative values are clock offsets between machines (each counts from its own boot). With
quantum <= 100 us the skew is well below one character time (573 us).

## 3. Gaps chosen by the sender are preserved

Experiment 2 busy-waits 100, 500 and 2000 us between bytes. The sender logged gaps of 130,
508 and 2008 us; the receiver measured 128, 514 and 2014 us (quantum 100 us). A receiver's
own timestamps are good enough to enforce Modbus t1.5 (860 us) and t3.5 (2005 us) on gaps
the sender creates.

## 4. The baud rate is not emulated

Eight bytes written back to back with `uart_poll_out` leave within 0-60 us, where 19200 baud
would take 8 x 573 = 4584 us. The STM32 USART model delivers bytes as fast as the CPU writes
them. Consequences for Modbus RTU:
- A frame arrives "instantly"; intra-frame gaps only appear if the firmware itself stalls
  between bytes (a printk, a busy wait, a context switch).
- Inter-frame silence is fully under the sender's control, so t3.5 checks are meaningful:
  a master that sends the next request right after the reply violates them.
- Bus utilisation must be computed from byte counts (11 bits per byte at 19200 baud), not
  from measured airtime.

## 5. Collisions interleave

When two machines transmit at the same virtual time, a third machine receives both byte
streams interleaved byte by byte (`a0 b1 b1 a1 b1 a2 ...`); nothing is lost or garbled. For
Modbus this is still a broken frame (CRC fails), which is the right observable outcome.

## 6. Determinism requires serial execution

Without `emulation SetGlobalSerialExecution true` two identical runs differ: timestamps by up
to 89 us on 104 of 126 events, and even the number of events. With serial execution, all six
node logs of two 20-s runs are byte-identical. It cost nothing measurable here (24.86 s vs
24.70 s wall for 6 machines x 20 virtual s).

## 7. Cost

- 3 machines, 2-3 virtual s: 5.8-7.7 s wall, 660-700 MB peak RSS (mostly Renode start-up).
- 6 machines, 20 virtual s: 24.7 s wall, 1.0 GB peak RSS, 4-CPU limit. Bus traffic in this
  run stops after 5 virtual s (the node's experiment window), so a scenario with continuous
  traffic for 30 s still needs its own measurement.

## Recommendations for AquaLine (`stm32f4-multi/modbus-water-plant`)

- Always `SetGlobalSerialExecution true` and quantum 100 us (`labkit.resc.Resc`:
  `serial_execution()`, `quantum(0.0001)`).
- Trusted nodes timestamp every received byte in the RX ISR with `k_cycle_get_64` and
  enforce t1.5/t3.5 on those timestamps; the validator never relies on airtime.
- Grade bus utilisation as `sum(frame bytes) * 11 / 19200` per second.
- Treat interleaved bytes from simultaneous senders as a collision (CRC failure, logged by
  the receiving node); the master is at fault if it starts a frame while a reply is pending.
