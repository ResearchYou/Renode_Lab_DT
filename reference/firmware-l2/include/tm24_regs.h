/* TM24 register map and bit names (datasheet section 4). */
#ifndef TM24_REGS_H
#define TM24_REGS_H

#define TM24_REG_ID        0x00
#define TM24_REG_STATUS    0x01
#define TM24_REG_CONTROL   0x02
#define TM24_REG_INT_ENABLE 0x03
#define TM24_REG_FIFO_LEVEL 0x04
#define TM24_REG_FIFO_DATA 0x05
#define TM24_REG_RESET     0x0F
#define TM24_REG_RAW_P     0x10
#define TM24_REG_RAW_T     0x13
#define TM24_REG_PROM      0x20

#define TM24_ST_BUSY          0x01
#define TM24_ST_DATA_READY    0x02
#define TM24_ST_FIFO_WATERMARK 0x04
#define TM24_ST_FIFO_OVERRUN  0x08
#define TM24_ST_POR_SEEN      0x10
#define TM24_ST_PROM_CRC_ERR  0x20

#define TM24_MODE_STANDBY    0
#define TM24_MODE_SINGLE     1
#define TM24_MODE_CONTINUOUS 2
#define TM24_OS_1            0
#define TM24_OS_8            3
#define TM24_OS_16           4

#define TM24_RESET_MAGIC     0x5A
#define TM24_WATERMARK       4
#define TM24_FIFO_CAP        16

#define TM24_IRQ_LINE        62

#endif /* TM24_REGS_H */
