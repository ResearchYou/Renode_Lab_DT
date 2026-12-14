# Hint ladder: rp2040-dual/i2c-humidity-lorawan

## Hint 1: where to start
Run the untouched lab once. It passes immediately, because the checks only look for a boot line, a sensor line and a LoRa line on the node and for a poll line on the master. A single working poll is already enough for that. The lab asks for more than it checks, so fix yourself a goal: one packet per second, five packets, a counter in each frame, and a report at the end. The starter firmware knows nothing of any of this. Pick the master first, it has a clear stopping point.

## Hint 2: give each LoRa frame an identity
`lora_transmit` in `firmware/node/main.c` is an empty shell: it reads the SX1276 version register and nothing more. Build the frame from the measured humidity. A byte `'H'` first, then one byte that goes up by one per packet from 0, then the humidity × 100 in two big-endian bytes, and write `sizeof(payload)` into `SX1276_REG_PAYLEN` before the burst into the FIFO. Keep the counter in the main loop, not inside the transmit function, so it survives between calls.

## Hint 3: sample faster, for a fixed number of packets
`SAMPLE_INTERVAL_MS` gives the rate, set it to 1000. The starter loop never ends. Count the frames in the loop condition and leave it once five are out, but let the node keep answering the master afterwards: after the sampling loop, stay in a loop that calls `i2c1_slave_poll()`. The master polls the *bridge* on its own bus, not your node, so the master output stays right even with a broken node; the node UART is the only proof that your node works. Read it with that in mind.

## Hint 4: how the node reads the sensor
`hdc1080_read_humidity` in the node is also only a shell. The HDC1080 at 0x40 measures on demand: write the humidity register 0x01, wait about 15 ms for the conversion, read two bytes back. The raw 16-bit value is scaled by the full 65536 range, so percent is `raw / 65536 * 100`. Feed one reading into `g_humidity_x100` and into the frame of the same sample; two reads per sample drift apart. Do not call the temperature register 0x00 yet.

## Hint 5: the master loop
`poll_node_humidity` in `firmware/master/main.c` is a shell, and so is the master's loop. `poll_node_humidity` writes register 0x01, waits, and reads two bytes; in the bridge model the wait only has to happen, the value comes back big-endian and `val / 100.0f` gives percent. Make the loop count, stop after `EXPECTED_POLLS` polls, and keep the previous reading to print its difference as `+x.xx %/poll`, `-x.xx` or `0`. The line format `[MASTER] Poll #n: humidity=X` must stay as it is; the validator greps it.

## Hint 6: near the solution
Print `[MASTER] TREND: rising`, `falling` or `flat` after the last poll, and a `[MASTER] Report: N readings` line first. On the node, name the number of samples and the interval as constants and say in one line when all packets are out. Check on every run that the third or fourth master poll still prints a value: the bridge answers regardless of your node, so `node not responding` lines are not fed back by the master and only the node UART sells your work.