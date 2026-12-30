/* MeterLink frame codec, design A. */
#include <string.h>
#include <meterlink.h>

uint16_t ml_fcs(const uint8_t *p, size_t n)
{
	uint16_t crc = 0xFFFF;

	for (size_t i = 0; i < n; i++) {
		crc ^= p[i];
		for (int b = 0; b < 8; b++) {
			crc = (crc & 1) ? (crc >> 1) ^ 0x8408 : crc >> 1;
		}
	}
	return crc ^ 0xFFFF;
}

static size_t stuff(uint8_t *out, size_t at, uint8_t byte)
{
	if (byte == ML_FLAG || byte == ML_ESC) {
		out[at++] = ML_ESC;
		byte ^= 0x20;
	}
	out[at++] = byte;
	return at;
}

size_t ml_build(uint8_t *out, uint8_t addr, uint8_t ctrl, const uint8_t *info, size_t len)
{
	uint8_t body[ML_BODY_MAX];
	size_t n = 0, at = 0;
	uint16_t fcs;

	if (len > ML_INFO_MAX) {
		return 0;
	}
	body[n++] = addr;
	body[n++] = ctrl;
	if (len > 0) {
		memcpy(body + n, info, len);
		n += len;
	}
	fcs = ml_fcs(body, n);
	body[n++] = fcs & 0xFF;
	body[n++] = fcs >> 8;

	out[at++] = ML_FLAG;
	for (size_t i = 0; i < n; i++) {
		at = stuff(out, at, body[i]);
	}
	out[at++] = ML_FLAG;
	return at;
}

bool ml_rx_byte(struct ml_rx *rx, uint8_t byte, struct ml_frame *out)
{
	if (byte == ML_FLAG) {
		bool good = false;

		if (rx->open && !rx->esc && rx->n >= 4 && rx->n <= ML_BODY_MAX) {
			uint16_t got = rx->buf[rx->n - 2] | (rx->buf[rx->n - 1] << 8);

			if (got == ml_fcs(rx->buf, rx->n - 2)) {
				out->addr = rx->buf[0];
				out->ctrl = rx->buf[1];
				out->len = rx->n - 4;
				memcpy(out->info, rx->buf + 2, out->len);
				good = true;
			}
		}
		rx->open = true;
		rx->esc = false;
		rx->n = 0;
		return good;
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
		rx->buf[rx->n++] = byte;	/* one past the limit marks a long frame */
	}
	return false;
}

bool ml_may_send(uint8_t vs, uint8_t va, uint8_t window)
{
	return ((vs - va) & 7) < window;
}

uint8_t ml_acked(uint8_t nr, uint8_t va, uint8_t vs)
{
	uint8_t newly = (nr - va) & 7;

	return newly <= ((vs - va) & 7) ? newly : 0;
}
