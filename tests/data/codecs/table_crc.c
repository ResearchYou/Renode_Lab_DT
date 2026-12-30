/* Another student's MeterLink codec: CRC by a 256-entry table, built once. */
#include <string.h>

#include <meterlink.h>

static uint16_t crc_table[256];
static bool table_ready;

static void build_table(void)
{
	for (int i = 0; i < 256; i++) {
		uint16_t c = (uint16_t)i;

		for (int k = 0; k < 8; k++) {
			c = (c & 1) ? (uint16_t)((c >> 1) ^ 0x8408) : (uint16_t)(c >> 1);
		}
		crc_table[i] = c;
	}
	table_ready = true;
}

uint16_t ml_fcs(const uint8_t *p, size_t n)
{
	uint16_t crc = 0xFFFF;

	if (!table_ready) {
		build_table();
	}
	for (size_t i = 0; i < n; i++) {
		crc = (uint16_t)((crc >> 8) ^ crc_table[(crc ^ p[i]) & 0xFF]);
	}
	return (uint16_t)(crc ^ 0xFFFF);
}

static size_t put_stuffed(uint8_t *out, uint8_t b)
{
	if (b == ML_FLAG || b == ML_ESC) {
		out[0] = ML_ESC;
		out[1] = (uint8_t)(b ^ 0x20);
		return 2;
	}
	out[0] = b;
	return 1;
}

size_t ml_build(uint8_t *out, uint8_t addr, uint8_t ctrl, const uint8_t *info, size_t len)
{
	uint8_t raw[ML_INFO_MAX + 4];
	size_t n = 0;

	raw[0] = addr;
	raw[1] = ctrl;
	for (size_t i = 0; i < len; i++) {
		raw[2 + i] = info[i];
	}
	uint16_t crc = ml_fcs(raw, len + 2);

	raw[len + 2] = (uint8_t)(crc & 0xFF);
	raw[len + 3] = (uint8_t)(crc >> 8);
	out[n++] = ML_FLAG;
	for (size_t i = 0; i < len + 4; i++) {
		n += put_stuffed(out + n, raw[i]);
	}
	out[n++] = ML_FLAG;
	return n;
}

bool ml_rx_byte(struct ml_rx *rx, uint8_t byte, struct ml_frame *out)
{
	if (byte == ML_FLAG) {
		uint8_t n = rx->n;
		bool good = rx->open && !rx->esc && n >= 4 && n <= ML_BODY_MAX;
		uint16_t got = (uint16_t)(rx->buf[n - 2] | (uint16_t)rx->buf[n - 1] << 8);

		rx->n = 0;
		rx->esc = false;
		rx->open = true;
		if (!good) {
			return false;
		}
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