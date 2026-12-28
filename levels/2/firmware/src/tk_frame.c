/* TurnKeeper: the frame codec. Pure: no clock, no wire; the host suite runs it.
 *
 *   55 FF type dst src len_hi len_lo header_check [data... check_lo check_hi]
 */
#include <string.h>

#include <turnkeeper.h>

#define HEAD    8		/* bytes up to and with the header check */
#define DROP_US 60000		/* a silence this long ends an unfinished frame */

/* both check values are reflected CRCs, sent inverted */
static uint16_t crc(uint16_t value, uint16_t poly, const uint8_t *p, size_t n)
{
	while (n--) {
		value ^= *p++;
		for (int bit = 0; bit < 8; bit++) {
			value = (value & 1) ? (value >> 1) ^ poly : value >> 1;
		}
	}
	return value;
}

uint8_t tk_header_crc(const uint8_t *p, size_t n)
{
	return crc(0xFF, 0x81, p, n);
}

uint16_t tk_data_crc(const uint8_t *p, size_t n)
{
	return crc(0xFFFF, 0x8408, p, n);
}

size_t tk_frame_build(uint8_t *out, uint8_t type, uint8_t dst, uint8_t src, const uint8_t *data, size_t len)
{
	out[0] = 0x55;
	out[1] = 0xFF;
	out[2] = type;
	out[3] = dst;
	out[4] = src;
	out[5] = len >> 8;
	out[6] = len & 0xFF;
	out[7] = ~tk_header_crc(out + 2, 5);
	if (len == 0) {
		return HEAD;
	}
	uint16_t check = ~tk_data_crc(data, len);

	memcpy(out + HEAD, data, len);
	out[HEAD + len] = check & 0xFF;
	out[HEAD + len + 1] = check >> 8;
	return HEAD + len + 2;
}

bool tk_rx_byte(struct tk_rx *rx, uint8_t byte, uint32_t t_us, struct tk_frame *out)
{
	if (t_us - rx->last_us > DROP_US) {
		rx->have = 0;
		rx->skip = 0;
	}
	rx->last_us = t_us;
	if (rx->skip > 0) {		/* inside a frame too long to keep */
		rx->skip--;
		return false;
	}
	if (rx->have < 2) {		/* hunting for 55 FF */
		if (byte == 0x55) {
			rx->buf[0] = byte;
			rx->have = 1;
		} else if (rx->have == 1 && byte == 0xFF) {
			rx->buf[1] = byte;
			rx->have = 2;
		} else {
			rx->have = 0;
		}
		return false;
	}
	rx->buf[rx->have++] = byte;
	if (rx->have < HEAD) {
		return false;
	}

	uint16_t len = rx->buf[5] << 8 | rx->buf[6];

	if (rx->have == HEAD) {
		if (byte != (uint8_t)~tk_header_crc(rx->buf + 2, 5)) {
			rx->have = 0;
			return false;
		}
		if (len > TK_MAX_DATA) {
			/* never ours: count it through, so nothing inside it is taken */
			rx->skip = len + 2;
			rx->have = 0;
			return false;
		}
	}
	if (len > 0 && rx->have < HEAD + len + 2) {
		return false;
	}
	rx->have = 0;
	if (len > 0) {
		uint16_t check = ~tk_data_crc(rx->buf + HEAD, len);

		if (rx->buf[HEAD + len] != (check & 0xFF) || rx->buf[HEAD + len + 1] != check >> 8) {
			return false;
		}
	}
	out->type = rx->buf[2];
	out->dst = rx->buf[3];
	out->src = rx->buf[4];
	out->len = len;
	memcpy(out->data, rx->buf + HEAD, len);
	return true;
}

/* Level 2, yours to write: the address after a, round the bus, and never self. */
uint8_t tk_next_address(uint8_t a, uint8_t self)
{
	ARG_UNUSED(a);
	ARG_UNUSED(self);
	return 0xFF;
}

/* Level 2, yours to write: how long the bus is silent before station self may make a new token. */
uint32_t tk_slot_us(uint8_t self)
{
	ARG_UNUSED(self);
	return 0;
}
