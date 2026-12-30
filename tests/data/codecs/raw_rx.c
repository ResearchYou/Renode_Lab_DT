/* Receiver that stores the bytes as they come (escapes included) and unstuffs at the flag. */
#include <string.h>

#include <meterlink.h>

static uint8_t raw[2 * ML_BODY_MAX + 2];

uint16_t ml_fcs(const uint8_t *p, size_t n)
{
	uint16_t crc = 0xFFFF;

	while (n--) {
		crc ^= *p++;
		for (int i = 0; i < 8; i++) {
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
	if (len > 0) {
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
		uint8_t body[2 * ML_BODY_MAX + 2];
		size_t bn = 0;
		bool trailing = false;
		bool opened = rx->open;

		for (uint8_t i = 0; i < rx->n; i++) {
			if (raw[i] == ML_ESC) {
				if (i + 1 >= rx->n) {
					trailing = true;
					break;
				}
				body[bn++] = (uint8_t)(raw[++i] ^ 0x20);
			} else {
				body[bn++] = raw[i];
			}
		}
		rx->n = 0;
		rx->open = true;
		rx->esc = false;
		if (!opened || trailing || bn < 4 || bn > ML_BODY_MAX) {
			return false;
		}
		uint16_t want = (uint16_t)(body[bn - 2] | (uint16_t)body[bn - 1] << 8);

		if (ml_fcs(body, bn - 2) != want) {
			return false;
		}
		out->addr = body[0];
		out->ctrl = body[1];
		out->len = (uint8_t)(bn - 4);
		memcpy(out->info, body + 2, out->len);
		return true;
	}
	if (!rx->open) {
		return false;
	}
	if (rx->n <= 2 * ML_BODY_MAX + 1) {
		raw[rx->n++] = byte;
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