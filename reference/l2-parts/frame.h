/* Level 2 parts: frames on the RS-485 bus. Level 1 has no frame code; see README.md. */
#ifndef UNDAVERDE_FRAME_H
#define UNDAVERDE_FRAME_H

#include <stddef.h>
#include <stdint.h>

#include "cfg.h"

#define FRAME_MAX_PAYLOAD 16
#define FRAME_MAX_LEN (3 + FRAME_MAX_PAYLOAD + 2)
#define FRAME_TYPE_PLAN 0x02

struct frame {
	uint8_t addr, type, len;
	uint8_t payload[FRAME_MAX_PAYLOAD];
};

/* CRC-16/CCITT-FALSE of len bytes. */
int crc16_ccitt_false(const uint8_t *buf, size_t len);
/* One whole frame <addr><type><len><payload><crc16 big endian>: 0 ok, <0 bad. */
int frame_parse(const uint8_t *buf, size_t len, struct frame *out);
/* PLAN payload (u16 cycle, u16 main, u16 offsets[4], big endian): 0 ok, <0 bad. */
int plan_decode(const struct frame *f, struct plan *p);

#endif
