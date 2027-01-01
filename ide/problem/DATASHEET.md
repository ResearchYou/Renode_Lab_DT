# TM24 digital pressure and temperature sensor — datasheet

The TM24 is an invented part for this bench; its register map and formulas are not those of any real device.

## 1. Features

- 24-bit pressure and 24-bit temperature conversion, both signed two's complement.
- Pressure range 300 to 1500 hPa; temperature range -40 to +85 degC; calibration words and
  factory temperature compensation stored in a 24-byte Programmable Read-Only Memory (PROM).
- Oversampling 1, 2, 4, 8, 16, 32 or 64; conversion time 0.6 to 8.2 ms (table 3).
- Single-shot conversions, or continuous conversions at 100 Hz (one every 10 ms).
- 16-sample First In, First Out buffer (FIFO), watermark at 4 samples, FIFO overrun flag and interrupt output.
- Serial Peripheral Interface (SPI) mode 0, up to 1 MHz; 6-bit register address; auto-increment inside a frame.
- Power-on-reset flag and a 16-bit Cyclic Redundancy Check (CRC-16) over the calibration PROM.
- Soft reset with a 2.8 ms quiet time.

## 2. Pin and bus description

| Pin | Direction | Function |
|---|---|---|
| VDD, GND | supply | 2.7 to 3.6 V; 1.5 mA during a conversion |
| SCLK | input | SPI clock, idle low (CPOL = 0) |
| MOSI | input | command and write data, sampled on the rising edge |
| MISO | output | read data, changes on the falling edge (CPHA = 0), high impedance when CS is high |
| CS | input | chip select, active low; a frame is one CS-low period |
| INT | output | active high level interrupt; push-pull, disabled at reset |

SPI mode 0, MSB first. The maximum clock is 1 MHz. Every frame begins with one command
byte:

- bit 7: R/W, 1 = read, 0 = write;
- bit 6: must be 0; a command byte with bit 6 set is still decoded and answered normally;
- bits 5:0: register address (0x00 to 0x3F).

In a read frame the master sends the command byte and then one 0x00 byte for each data byte
it wants; the chip drives the data bytes on MISO. In a write frame the master sends the
command byte and then one or more data bytes. The address increments after each data byte
of the frame (0x3F wraps to 0x00), except when reading FIFO_DATA: a read from FIFO_DATA
streams the FIFO bytes and the address stays at FIFO_DATA until CS rises.

A frame is at most 97 bytes long: one command byte and at most 96 data bytes (the 16 FIFO
samples of 6 bytes each). CS must return high between frames, for at least 1 us.

### Frame diagrams

```
read:   CS ‾‾\________________________/‾‾
        MOSI   [1 a5:a0][0x00]...[0x00]
        MISO   [  ---  ][D0  ]...[Dn-1]
                       ^ first data byte is the register at the command address

write:  CS ‾‾\____________________/‾‾
        MOSI   [0 a5:a0][V0][V1]...
        MISO   [  ---  ][--][--]...
```

The two raw registers are adjacent, PRESSURE_RAW at 0x10 to 0x12 and TEMPERATURE_RAW at
0x13 to 0x15, each most significant byte first, so the address auto-increment reaches both
inside one frame. Section 5 says when the pair is latched.

## 3. Timing

| Parameter | Value | Unit |
|---|---|---|
| SPI clock | 0.1 to 1.0 | MHz |
| CS high between frames | at least 1 | us |
| Soft-reset quiet time (CS rising of the reset frame to next CS falling) | 2.8 | ms |
| Conversion time at oversampling 1 (code 0) | 0.6 | ms |
| Conversion time at oversampling 2 (code 1) | 1.2 | ms |
| Conversion time at oversampling 4 (code 2) | 2.2 | ms |
| Conversion time at oversampling 8 (code 3) | 4.1 | ms |
| Conversion time at oversampling 16 (code 4) | 5.8 | ms |
| Conversion time at oversampling 32 (code 5) | 7.0 | ms |
| Conversion time at oversampling 64 (code 6) | 8.2 | ms |
| Continuous mode conversion period | 10.0 | ms |

After a soft reset the interface ignores every frame for 2.8 ms: MISO returns 0xFF and
writes are ignored. A frame that starts before the quiet time has ended is ignored in full.

## 4. Register map

Reset values are after a soft reset, except STATUS bits 4 and 5, which a soft reset does not
change: STATUS reads 0x10, 0x30, 0x00 or 0x20 according to POR_SEEN (1 after power-on or a
brown-out) and PROM_CRC_ERR (1 when the PROM CRC is bad).

| Addr | Name | R/W | Reset | Description |
|---|---|---|---|---|
| 0x00 | CHIP_ID | R | 0x24 | identity byte |
| 0x01 | STATUS | R/W1C (write 1 to clear) | 0x10/0x30/0x00/0x20 | bits below; bits 4 and 5 kept across a soft reset |
| 0x02 | CONTROL | R/W | 0x00 | mode and oversampling |
| 0x03 | INT_ENABLE | R/W | 0x00 | interrupt source enables |
| 0x04 | FIFO_LEVEL | R | 0x00 | number of samples in the FIFO, 0 to 16 |
| 0x05 | FIFO_DATA | R | 0x00 | FIFO read port, 6 bytes per sample |
| 0x06-0x0E | reserved | R | 0x00 | reads 0, writes ignored |
| 0x0F | RESET | W | - | write 0x5A for a soft reset; other values ignored |
| 0x10-0x12 | PRESSURE_RAW | R | 0x000000 | 24-bit signed, MSB at 0x10 |
| 0x13-0x15 | TEMPERATURE_RAW | R | 0x000000 | 24-bit signed, MSB at 0x13 |
| 0x16-0x1F | reserved | R | 0x00 | reads 0, writes ignored |
| 0x20-0x37 | PROM | R | factory | 24 bytes, section 6 |
| 0x38-0x3F | reserved | R | 0x00 | reads 0, writes ignored |

Writes to any read-only register, including the raw registers and the PROM, are ignored.

STATUS (0x01):

| Bit | Name | Meaning |
|---|---|---|
| 0 | BUSY | a conversion is in progress |
| 1 | DATA_READY | a conversion has completed since the last raw read |
| 2 | FIFO_WATERMARK | FIFO_LEVEL is 4 or more |
| 3 | FIFO_OVERRUN | a sample arrived while the FIFO held 16; write 1 to clear |
| 4 | POR_SEEN | set by power-on and by a brown-out; write 1 to clear |
| 5 | PROM_CRC_ERR | set when the PROM CRC does not match; read-only |
| 6,7 | - | 0 |

CONTROL (0x02):

| Bits | Name | Values |
|---|---|---|
| 1:0 | MODE | 0 standby, 1 single shot, 2 continuous 100 Hz; 3 reserved |
| 4:2 | OSR (oversampling ratio) | 0 to 6: oversampling 1, 2, 4, 8, 16, 32, 64; 7 reserved |
| 7:5 | - | write 0, read 0 |

After a single-shot conversion completes, MODE reads back 0 (standby). INT_ENABLE (0x03):
bit 0 enables the data-ready interrupt, bit 1 enables the FIFO watermark interrupt; bits 7:2
are stored and read back as written and have no function. INT is high when
`(INT_ENABLE.bit0 and DATA_READY)` or `(INT_ENABLE.bit1 and FIFO_LEVEL >= 4)`, and low
otherwise. Reading a raw register clears DATA_READY; popping FIFO samples below 4 clears the
watermark condition.

## 5. Raw registers and the latch

PRESSURE_RAW and TEMPERATURE_RAW hold the most recent completed conversion. Reading a raw
register as the first data byte of a frame from address 0x10 or 0x13 latches the pair
together; the following bytes of the same frame, up to 0x15, return the latched pressure
and temperature, even if a new conversion completes during the frame. A read frame whose
first data byte is at 0x11, 0x12, 0x14 or 0x15 returns 0 in those bytes unless a pair was
already latched earlier in the same frame. The latch is released when CS rises. Reading
0x10 to 0x15 in a second frame latches the current pair again. Two frames may therefore
straddle a conversion, and then hold the pressure of the older sample and the temperature
of the newer one.

If a raw register is read while BUSY is 1, the chip returns the previous output sample (the
sample from before the running conversion) and BUSY stays 1. The pair is latched as above.
A read while BUSY does not stop or restart the conversion.

## 6. PROM layout and CRC

The 24-byte PROM at 0x20 to 0x37:

| Bytes | Content |
|---|---|
| 0-1 | C1, signed 16-bit, big-endian |
| 2-3 | C2 |
| 4-5 | C3 |
| 6-7 | C4 |
| 8-9 | C5 |
| 10-11 | C6 |
| 12-13 | C7 |
| 14-15 | C8 |
| 16-17 | C9 |
| 18-19 | C10 |
| 20-21 | reserved, 0xFF, 0xFF |
| 22-23 | CRC-16, big-endian |

CRC-16/CCITT-FALSE: polynomial 0x1021, initial value 0xFFFF, no bit reflection, no final
XOR, computed over bytes 0 to 21 (all 22 bytes including the two reserved 0xFF bytes).
The check value of the ASCII string `123456789` is 0x29b1.

Worked example: C1..C10 = 8400, -130, 200, -420, 120, -40, -28, 22, -650, 800. The first
22 PROM bytes in hex are

`20d0ff7e00c8fe5c0078ffd8ffe40016fd760320ffff`

and the CRC is 0x4992, so bytes 22 and 23 are `49 92` and the 24-byte PROM is

`20d0ff7e00c8fe5c0078ffd8ffe40016fd760320ffff4992`.

The chip sets PROM_CRC_ERR if its stored CRC does not equal the CRC of bytes 0 to 21.

## 7. Conversion modes

**Standby (MODE 0).** No conversions. FIFO contents are kept. Writing CONTROL with MODE 0
stops a running continuous conversion sequence at once.

**Single shot (MODE 1).** Writing CONTROL with MODE 1 and an oversampling code starts one
conversion; BUSY is 1 and DATA_READY is 0 until the conversion time of table 3 has elapsed.
Then the output registers take the new pressure and temperature, DATA_READY becomes 1,
BUSY becomes 0 and MODE reads back 0. A new single shot overwrites the output registers.

**Continuous (MODE 2).** Writing CONTROL with MODE 2 and an oversampling code clears the FIFO
and starts conversions at a fixed 10 ms period; the first conversion starts when the
CONTROL data byte is received, and each conversion completes after the conversion time of
table 3 (for example 5.8 ms at oversampling 16). Every completed conversion updates the
output registers, sets DATA_READY and is appended to the FIFO with a six-byte record:
P[23:16], P[15:8], P[7:0], T[23:16], T[15:8], T[7:0], pressure first, each 24-bit value
two's complement.

## 8. FIFO and interrupt

The FIFO holds 16 samples. FIFO_LEVEL gives the number of samples still in it. A read from
FIFO_DATA returns the oldest sample's bytes in order; after the sixth byte the sample is
removed and FIFO_LEVEL falls by one. A frame may read many samples; the address stays at
FIFO_DATA for the whole frame. A sample interrupted by CS rising is continued by the next
FIFO_DATA read.

When a sample completes and the FIFO already holds 16 samples, the oldest sample is
discarded and the new one is appended; FIFO_OVERRUN is set and stays set until 1 is written
to STATUS bit 3.

When FIFO_LEVEL reaches 4, STATUS.FIFO_WATERMARK is set and INT rises if INT_ENABLE bit 1
is set. The watermark bit and INT fall (if no other condition is active) as soon as a FIFO
read lowers FIFO_LEVEL below 4, that is when the sixth byte of a sample is read; within a
frame that reads several samples INT falls before CS rises. INT_ENABLE bit 0 raises INT on
DATA_READY, cleared by a raw read. The interrupt is a level: it stays high until its source
is cleared.

In continuous mode a conversion completes every 10.0 ms and its record is appended at that
instant. A record holds no time and no sequence number. The watermark interrupt rises at the
instant the fourth sample is appended. Conversions go on while the FIFO is being read, so a
read may find a sample that was appended after INT rose.

General rule: if a watermark interrupt at `t` is followed by a drain of `n` samples
(`n` = 4 when the drain starts before the next conversion, and more when it starts later),
the newest of them was complete at `t + 10 (n - 4)` ms, and each older one 10 ms before the
next.

Example. The FIFO is empty and conversions complete at 1204, 1214, 1224 and 1234 ms after
power-on. INT rises at 1234 ms. A read that starts before 1244 ms finds FIFO_LEVEL 4; the
first record it returns is the sample of 1204 ms. A read that starts after 1244 ms and
before 1254 ms finds FIFO_LEVEL 5, and the fifth record is the sample of 1244 ms.

## 9. Compensation

The calibration words are signed 16-bit integers. P_raw and T_raw are signed 24-bit
integers. All shifts are arithmetic right shifts (floor toward minus infinity). Temperature
is in 0.01 degC and pressure in Pa.

```
dT   = T_raw - C5
dP   = P_raw - C10
dT2  = (dT * dT) >> 12
dPdT = (dP * dT) >> 12
T = C6 + ((C7 * dT) >> 13) + ((C8 * dT2) >> 26)
P = C1 + ((C2 * dT) >> 16) + ((C3 * dP) >> 12) + ((C4 * dPdT) >> 28) + ((C9 * dT2) >> 30)
```

Range: the formula is defined on exact integers. For most parts the products `dT*dT`,
`dP*dT`, `C8*dT2`, `C4*dPdT` and `C9*dT2`, taken before their shift, do not fit in 32 bits.
The results P and T fit in signed 32-bit integers.

Worked example, using the calibration words of section 6:
p_raw = 1870235 and t_raw = -631834.

```
dT = -631954        dP = 1869435
dT2 = 97501430      dPdT = -288426984
c7dT = 17694712     c8dT2 = 2145031460
c2dT = 82154020     c3dP = 373887000
c4dPdT = 121139333280   c9dT2 = -63375929500
t1 = 2159           t2 = 31
p2 = 1253           p3 = 91281
p4 = 451            p5 = -60
P = 101325 Pa       T = 2150
```

## 10. Power-on, soft reset, brown-out

On power-on the chip sets POR_SEEN, sets PROM_CRC_ERR if the PROM CRC is bad, holds the
output registers at 0x000000, clears the FIFO and configuration, and may answer 0xFF on
reads for up to 200 ms while the PROM is loaded; writes in that time are ignored. How long
it takes differs from one power-on to the next. When that time has ended, CHIP_ID reads
0x24.

A soft reset (write 0x5A to RESET) clears configuration, FIFO, overrun, DATA_READY and BUSY,
drives INT low, returns the output registers to 0x000000, and ignores all frames for 2.8 ms
after the CS rising edge of the reset frame. POR_SEEN and PROM_CRC_ERR are not changed by a
soft reset.

A brown-out (supply below 2.4 V) resets configuration, FIFO, overrun, BUSY, DATA_READY and
the output registers, drives INT low, sets POR_SEEN, and does not change the PROM. A
brown-out that occurs during a frame takes effect at that frame's CS rising edge. The
interface is available again when the supply returns; no 2.8 ms quiet time follows a
brown-out. POR_SEEN stays set until 1 is written to STATUS bit 4.
