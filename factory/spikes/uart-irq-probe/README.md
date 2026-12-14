# UART interrupt and link-break probe (Renode 1.16.1, Zephyr 4.4.1, stm32f4_disco)

Two STM32F4 machines, the same firmware ([node/src/main.c](node/src/main.c)): every 100 ms
each sends 8 bytes on USART1, USART3 and UART4 and counts, per line, RX interrupts and bytes.
Each line pair is on its own UART hub. [node/boards/stm32f4_disco.overlay](node/boards/stm32f4_disco.overlay)
enables the three UARTs (pinctrl is required by the Zephyr driver even though Renode models
no pins).

Run on the cluster (the `.resc` is chosen with `RESC`):

```bash
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware factory/spikes/uart-irq-probe \
  --firmware-path /work/p --cpu 2 --mem 2Gi --id <id> [--env RESC=break] --cmd 'bash /work/p/run.sh'
```

## Results (2026-12-14)

- **Three interrupt-driven UARTs at once work** ([probe.resc](probe.resc), run
  `cz-uart3-probe`): both machines receive 80 of 80 bytes on every line, one ISR call per
  8-byte burst (bytes arrive back to back; the baud rate is not emulated). Build plus 1.2
  virtual s of two machines: 22 s.
- **A timed link break works from the `.resc` alone** ([break.resc](break.resc), run
  `cz-uart-break2`): `connector Disconnect sysbus.uart4 h4` on one machine between two
  `emulation RunFor` segments cuts that line in both directions; `connector Connect` restores
  it. The three bursts sent during the 0.3 s break are dropped, not queued (56 of 80 bytes
  arrive on each side), traffic resumes at the next send, and the other two lines are not
  affected. The break edges are at `RunFor` boundaries, so they are deterministic in virtual
  time. A frame cannot be cut in the middle unless the sender spaces its bytes, because a
  burst is delivered at once.
