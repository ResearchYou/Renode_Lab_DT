/* Student codec whose window test is written as "outstanding != window". */
#include <string.h>

#include <meterlink.h>

uint16_t ml_fcs(const uint8_t *p, size_t n)
{
	uint16_t c = 0xFFFF;

	for (size_t i = 0; i < n; i++) {
		c ^= p[i];
		for (int k = 0; k < 8; k++) {
			c = (c & 1) ? (uint16_t)((c >> 1) ^ 0x8408) : (uint16_t)(c >> 1);
		}
	}
	return (uint16_t)(c ^ 0xFFFF);
}

size_t ml_build(uint8_t *out, uint8_t addr, uint8_t ctrl, const uint8_t *info, size_t len)
{
	uint8_t tmp[ML_INFO_MAX + 4];
	size_t n = 0;

	tmp[0] = addr;
	tmp[1] = ctrl;
	memcpy(tmp + 2, info, len);
	uint16_t crc = ml_fcs(tmp, len + 2);

	tmp[len + 2] = (uint8_t)crc;
	tmp[len + 3] = (uint8_t)(crc >> 8);
	out[n++] = ML_FLAG;
	for (size_t i = 0; i < len + 4; i++) {
		uint8_t b = tmp[i];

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
		bool ok = rx->open && !rx->esc && n >= 4 && n <= ML_BODY_MAX;

		rx->n = 0;
		rx->esc = false;
		rx->open = true;
		if (!ok) {
			return false;
		}
		uint16_t got = (uint16_t)rx->buf[n - 2] | (uint16_t)rx->buf[n - 1] << 8;

		if (ml_fcs(rx->buf, n - 2) != got) {
			return false;
		}
		out->addr = rx->buf[0];
		out->ctrl = rx->buf[1];
		out->len = (uint8_t)(n - 4);
		memcpy(out->info, rx->buf + 2, out->len);
		return true;
	}
	if (!rx->open) {
		return false;
	}
	if (byte == ML_ESC) {
		rx->esc = true;
	} else if (rx->esc) {
		rx->esc = false;
		if (rx->n <= ML_BODY_MAX) {
			rx->buf[rx->n++] = (uint8_t)(byte ^ 0x20);
		}
	} else if (rx->n <= ML_BODY_MAX) {
		rx->buf[rx->n++] = byte;
	}
	return false;
}

bool ml_may_send(uint8_t vs, uint8_t va, uint8_t window)
{
	return (uint8_t)((vs - va) & 7) != window;
}

uint8_t ml_acked(uint8_t nr, uint8_t va, uint8_t vs)
{
	uint8_t n = (uint8_t)((nr - va) & 7);
	uint8_t sent = (uint8_t)((vs - va) & 7);

	return n <= sent ? n : 0;
}