/* Smoke firmware of MeterLink step 1: the frame codec. Not the reference. */
#include <string.h>

#include <meterlink.h>

uint16_t ml_fcs(const uint8_t *p, size_t n)
{
#ifdef WRONG_FCS_INIT
	uint16_t c = 0x0000;
#else
	uint16_t c = 0xFFFF;
#endif

	while (n--) {
		c ^= *p++;
		for (int i = 0; i < 8; i++) {
			c = (c & 1) ? (c >> 1) ^ 0x8408 : c >> 1;
		}
	}
	return c ^ 0xFFFF;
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
	uint16_t c = ml_fcs(body, len + 2);

	body[len + 2] = (uint8_t)(c & 0xFF);
	body[len + 3] = (uint8_t)(c >> 8);
	out[n++] = ML_FLAG;
	for (size_t i = 0; i < len + 4; i++) {
		uint8_t b = body[i];

#ifdef WRONG_NO_STUFF
		if (0) { /* wrong: 0x7E / 0x7D are not escaped */
#else
		if (b == ML_FLAG || b == ML_ESC) {
#endif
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
		uint16_t c = (uint16_t)(raw[n - 2] | raw[n - 1] << 8);

		if (ml_fcs(raw, n - 2) != c) {
			return false;
		}
		out->addr = raw[0];
		out->ctrl = raw[1];
		out->len = (uint8_t)(n - 4);
		memcpy(out->info, raw + 2, n - 4);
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
#ifdef WRONG_ACK_NO_MOD
	uint8_t n = (uint8_t)(nr - va);
	uint8_t sent = (uint8_t)(vs - va);
#else
	uint8_t n = (uint8_t)((nr - va) & 7);
	uint8_t sent = (uint8_t)((vs - va) & 7);
#endif

	return n <= sent ? n : 0;
}