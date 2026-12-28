/* Smoke firmware: the frame codec. Not the reference. */
#include <string.h>

#include <turnkeeper.h>

#define FRAME_DROP_US 60000

static uint8_t crc8(uint8_t crc, uint8_t b)
{
	crc ^= b;
	for (int i = 0; i < 8; i++) {
		crc = (crc & 1) ? (crc >> 1) ^ 0x81 : crc >> 1;
	}
	return crc;
}

static uint16_t crc16(uint16_t crc, uint8_t b)
{
	crc ^= b;
	for (int i = 0; i < 8; i++) {
		crc = (crc & 1) ? (crc >> 1) ^ 0x8408 : crc >> 1;
	}
	return crc;
}

uint8_t tk_header_crc(const uint8_t *p, size_t n)
{
	uint8_t c = 0xFF;

	while (n--) {
		c = crc8(c, *p++);
	}
	return c;
}

uint16_t tk_data_crc(const uint8_t *p, size_t n)
{
	uint16_t c = 0xFFFF;

	while (n--) {
		c = crc16(c, *p++);
	}
	return c;
}

size_t tk_frame_build(uint8_t *out, uint8_t type, uint8_t dst, uint8_t src, const uint8_t *data, size_t len)
{
	const uint8_t head[8] = { 0x55, 0xFF, type, dst, src, len >> 8, len & 0xFF, 0 };
	size_t n = sizeof(head);

	memcpy(out, head, sizeof(head));
	out[7] = ~tk_header_crc(out + 2, 5);
	if (len > 0) {
		uint16_t c = ~tk_data_crc(data, len);

		memcpy(out + n, data, len);
		n += len;
		out[n++] = c & 0xFF;
		out[n++] = c >> 8;
	}
	return n;
}

/* for the measurement of long frames: good headers of a frame too long to keep */
uint32_t smoke_long_frames;

bool tk_rx_byte(struct tk_rx *rx, uint8_t byte, uint32_t t_us, struct tk_frame *out)
{
	uint16_t len;

	if ((rx->have > 0 || rx->skip > 0) && t_us - rx->last_us > FRAME_DROP_US) {
		rx->have = 0;
		rx->skip = 0;
	}
	rx->last_us = t_us;
	if (rx->skip > 0) {
		rx->skip--;
		return false;
	}
	if (rx->have == 0) {
		if (byte == 0x55) {
			rx->buf[rx->have++] = byte;
		}
		return false;
	}
	if (rx->have == 1 && byte != 0xFF) {
		rx->have = (byte == 0x55) ? 1 : 0;
		return false;
	}
	rx->buf[rx->have++] = byte;
	if (rx->have < 8) {
		return false;
	}
	len = rx->buf[5] << 8 | rx->buf[6];
	if (rx->have == 8) {
		if ((uint8_t)~tk_header_crc(rx->buf + 2, 5) != rx->buf[7]) {
			rx->have = 0;
			return false;
		}
		if (len > TK_MAX_DATA) {
			rx->skip = len + 2;
			rx->have = 0;
			smoke_long_frames++;
			return false;
		}
	}
	if (rx->have < (len ? len + 10 : 8)) {
		return false;
	}
	rx->have = 0;
	if (len > 0 && tk_data_crc(rx->buf + 8, len + 2) != 0xF0B8) {
		return false;
	}
	out->type = rx->buf[2];
	out->dst = rx->buf[3];
	out->src = rx->buf[4];
	out->len = len;
	memcpy(out->data, rx->buf + 8, len);
	return true;
}

uint8_t tk_next_address(uint8_t a, uint8_t self)
{
	a = (a + 1) % (TK_MAX_MASTER + 1);
	return a == self ? (a + 1) % (TK_MAX_MASTER + 1) : a;
}

uint32_t tk_slot_us(uint8_t self)
{
	return 500000u + 10000u * self;
}
