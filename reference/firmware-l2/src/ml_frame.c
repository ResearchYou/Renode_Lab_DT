/* MeterLink: the frame codec (level 2 reference).
 *
 * ml_fcs: CRC-16/X-25 (reflected 0x8408, start 0xFFFF, final XOR 0xFFFF).
 * ml_build: flag, address, control, information, check low byte, check high byte, flag,
 *           with 0x7E and 0x7D byte-stuffed as 0x7D 0x5E and 0x7D 0x5D.
 * ml_rx_byte: one received byte; true when out holds a whole good frame.
 * ml_may_send: whether a sender with send number vs and oldest unacknowledged va may send
 *              one more frame under the announced window.
 * ml_acked: how many sent frames an acknowledgement number nr newly acknowledges, 0 if nr
 *           is not between va and vs.
 */
#include <string.h>

#include <meterlink.h>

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
		uint8_t raw[ML_BODY_MAX + 1];
		uint8_t n = rx->n;
		bool opened = rx->open;
		bool esc = rx->esc;

		memcpy(raw, rx->buf, n);
		rx->n = 0;
		rx->esc = false;
		rx->open = true;
		if (!opened || esc || n < 4 || n > ML_BODY_MAX) {
			return false;
		}
		uint16_t want = (uint16_t)(raw[n - 2] | (uint16_t)raw[n - 1] << 8);

		if (ml_fcs(raw, n - 2) != want) {
			return false;
		}
		out->addr = raw[0];
		out->ctrl = raw[1];
		out->len = (uint8_t)(n - 4);
		memcpy(out->info, raw + 2, out->len);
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