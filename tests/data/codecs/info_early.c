/* Student codec that writes out->addr, ctrl and info as the bytes arrive, before the check. */
#include <string.h>

#include <meterlink.h>

uint16_t ml_fcs(const uint8_t *p, size_t n)
{
	uint16_t crc = 0xFFFF;

	for (size_t i = 0; i < n; i++) {
		crc ^= p[i];
		for (int k = 0; k < 8; k++) {
			crc = (crc & 1) ? (uint16_t)((crc >> 1) ^ 0x8408) : (uint16_t)(crc >> 1);
		}
	}
	return (uint16_t)(crc ^ 0xFFFF);
}

size_t ml_build(uint8_t *out, uint8_t addr, uint8_t ctrl, const uint8_t *info, size_t len)
{
	uint8_t body[ML_INFO_MAX + 4];
	size_t n = 0;

	body[0] = addr;
	body[1] = ctrl;
	if (len) {
		memcpy(body + 2, info, len);
	}
	uint16_t crc = ml_fcs(body, len + 2);

	body[len + 2] = (uint8_t)(crc & 0xFF);
	body[len + 3] = (uint8_t)(crc >> 8);
	out[n++] = ML_FLAG;
	for (size_t i = 0; i < len + 4; i++) {
		uint8_t b = body[i];

		if (b == ML_FLAG || b == ML_ESC) {
			out[n++] = ML_ESC;
			out[n++] = (uint8_t)(b ^ 0x20);
		} else {
			out[n++] = b;
		}
	}
	out[n++] = ML_FLAG;
	return n;
}

bool ml_rx_byte(struct ml_rx *rx, uint8_t byte, struct ml_frame *out)
{
	if (byte == ML_FLAG) {
		uint8_t n = rx->n;
		bool opened = rx->open;
		bool esc = rx->esc;

		rx->n = 0;
		rx->esc = false;
		rx->open = true;
		if (!opened || esc || n < 4 || n > ML_BODY_MAX) {
			return false;
		}
		uint16_t want = (uint16_t)(rx->buf[n - 2] | (uint16_t)rx->buf[n - 1] << 8);

		out->addr = rx->buf[0];
		out->ctrl = rx->buf[1];
		out->len = (uint8_t)(n - 4);
		for (uint8_t i = 0; i < out->len; i++) {
			out->info[i] = rx->buf[2 + i];
		}
		if (ml_fcs(rx->buf, n - 2) != want) {
			return false;
		}
		return true;
	}
	if (!rx->open) {
		return false;
	}
	if (byte == ML_ESC) {
		rx->esc = true;
		return false;
	}
	if (rx->esc) {
		byte ^= 0x20;
		rx->esc = false;
	}
	if (rx->n <= ML_BODY_MAX) {
		rx->buf[rx->n++] = byte;
	}
	return false;
}

bool ml_may_send(uint8_t vs, uint8_t va, uint8_t window)
{
	return (uint8_t)((vs - va) & 7) < window;
}

uint8_t ml_acked(uint8_t nr, uint8_t va, uint8_t vs)
{
	uint8_t n = (uint8_t)((nr - va) & 7);
	uint8_t sent = (uint8_t)((vs - va) & 7);

	return n <= sent ? n : 0;
}