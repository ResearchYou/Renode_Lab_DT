# STMP v1 — a master/slave SPI protocol

Two STM32F746 boards are wired master to slave over SPI and run the same firmware. The
master half is the test client and is already written. The slave half still has to be
filled in: it must decode each request, answer it and keep its counters honest. A test
harness drives ten exchanges over the emulated bus and checks every byte.

## What to implement

There are three `TODO n:` comments in the code. They are the whole task:

1. `stmp_crc8()` in `firmware/protocol.h` — the CRC described below.
2. `stmp_get_u32le()` / `stmp_put_u32le()` in `firmware/protocol.h` — decode and encode a
   32-bit value little-endian, lowest byte first.
3. The request handling in `DMA2_Stream2_IRQHandler` in `firmware/main.c` — replace the
   placeholder answer with the five cases below.

Leave the master test loop and the hardware setup alone. When you are done there must be
no compiler warning.

## Frame layout

Every frame is exactly 21 bytes, in either direction:

| Offset | Size | Field   | Value                                          |
|--------|------|---------|------------------------------------------------|
| 0      | 1    | MAGIC   | `0xA5`, start of frame                         |
| 1      | 1    | SEQ     | 1–255, matches the exchange number             |
| 2      | 1    | CMD     | opcode, see the table below                    |
| 3      | 1    | FLAGS   | `0x00`                                         |
| 4–18   | 15   | PAYLOAD | command data, zero padded                      |
| 19     | 1    | CRC     | CRC-8/SMBUS over bytes 0–18                    |
| 20     | 1    | GUARD   | `0x55`, end of frame                           |

The CRC is CRC-8/SMBUS: polynomial `0x07` (x⁸ + x² + x + 1), initial value `0x00`, no
input or output reflection, no final XOR. The check value of the string `"123456789"` is
`0xF4`. A response carries the SEQ of its request and is finalized with the CRC over its
own bytes 0–18.

## Opcodes

| Request                         | Answer                          |
|---------------------------------|---------------------------------|
| `0x10` PING_REQ, no payload     | `0x11` PING_RSP, `payload[0]` = SEQ |
| `0x20` REG_WR, `[0]`=reg, `[1:4]`=value LE | `0x21` REG_WR_ACK, `[0]`=reg, `[1]`=status |
| `0x30` REG_RD, `[0]`=reg        | `0x31` REG_RD_RSP, `[0]`=reg, `[1:4]`=value LE |
| `0x40` STAT_REQ, no payload     | `0x41` STAT_RSP, see below      |
| anything else                   | `0x41` STAT_RSP, `payload[0]` = `ERR_CMD` |

Register ids are 0–15 and index a 16-entry `uint32_t` register file that persists for the
run. An id of 16 or more answers status `ERR_REG`.

The STAT answer holds three little-endian 32-bit values: `rx_count` at `[0:3]`,
`tx_count` at `[4:7]`, `err_count` at `[8:11]`.

## Status and counters

`REG_WR_ACK` status byte: `0x00` OK, `0x01` ERR_REG, `0x02` ERR_CMD, `0x03` ERR_CRC.
The first three arrive inside a `STAT_RSP` payload when a request is not a well-formed
register operation or its opcode is unknown.

- `rx_count` counts every request received, including the one being answered now.
- `tx_count` counts the responses already sent before the current one. It is increased
  after the answer is built.
- `err_count` counts rejected requests: bad CRC, unknown opcode, register id out of range.

So the STAT request at exchange 7 answers `rx=7 tx=6`. A frame whose MAGIC, FLAGS, GUARD
or CRC is wrong is answered with `STAT_RSP` and status `ERR_CRC`.

## Test sequence

The harness runs exactly these ten exchanges, SEQ 1 to 10:

| SEQ | Master sends                             | Slave answers   |
|-----|------------------------------------------|-----------------|
| 1, 2 | PING_REQ                                | PING_RSP echoing SEQ |
| 3   | REG_WR reg 0, value `0xCAFEBABE`         | REG_WR_ACK, OK  |
| 4   | REG_RD reg 0                             | REG_RD_RSP `0xCAFEBABE` |
| 5   | REG_WR reg 1, value `0xDEAD1234`         | REG_WR_ACK, OK  |
| 6   | REG_RD reg 1                             | REG_RD_RSP `0xDEAD1234` |
| 7   | STAT_REQ                                 | STAT_RSP `rx=7 tx=6` |
| 8   | PING_REQ                                 | PING_RSP echoing SEQ |
| 9   | REG_RD reg 0                             | REG_RD_RSP `0xCAFEBABE` (still there) |
| 10  | STAT_REQ                                 | STAT_RSP `rx=10 tx=9` |

The sequence is fixed: an extra diagnostic exchange of your own changes the packet counts
and fails the run. `PROTOCOL.md` lists the exact expected bytes of every frame.

## Running it

From the repository root:

```
./run.sh up digital-twin
```

Read the output files under `output/`: `output/master_uart.txt` and
`output/slave_uart.txt` hold the two UART logs, `output/renode.log` the SPI bus trace, and
`output/report.html` a rendered report of the checks. The run exit code is 0 only when
every check passes.