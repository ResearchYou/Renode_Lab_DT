/* Student codec whose ml_build pushes each byte through a stuffing helper. */
#include <string.h>

#include <meterlink.h>

struct sink {
	uint8_t *out;
	size_t n;
};

static void emit(struct sink *s, uint8_t b)
{
	if (b == ML_FLAG || b == ML_ESC) {
		s->out[s->n++] = ML_ESC;
		s->out[s->n++] = (uint8_t)(b ^ 0x20);
	} else {
		s->out[s->n++] = b;
	}
}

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
	uint16_t crc = 0xFFFF;
	struct sink s = { out, 0 };

	out[s.n++] = ML_FLAG;
	emit(&s, addr);
	emit(&s, ctrl);
	for (size_t i = 0; i < len; i++) {
		emit(&s, info[i]);
	}
	uint8_t tmp[ML_INFO_MAX + 2];

	tmp[0] = addr;
	tmp[1] = ctrl;
	if (len) {
		memcpy(tmp + 2, info, len);
	}
	crc = ml_fcs(tmp, len + 2);
	emit(&s, (uint8_t)(crc & 0xFF));
	emit(&s, (uint8_t)(crc >> 8));
	out[s.n++] = ML_FLAG;
	return s.n;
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

		if (ml_fcs(rx->buf, n - 2) != want) {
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