#include "codec.h"

#include <zephyr/sys/byteorder.h>

#define CRC16_POLY 0x1021u
#define CRC16_INIT 0xFFFFu

uint8_t pg_payload_len(uint8_t type)
{
	switch (type) {
	case PG_TYPE_INPUT:
		return PG_INPUT_LEN;
	case PG_TYPE_OUTPUT:
		return PG_OUTPUT_LEN;
	case PG_TYPE_XSTATE:
		return PG_XSTATE_LEN;
	case PG_TYPE_STATUS:
		return PG_STATUS_LEN;
	case PG_TYPE_HMI:
		return PG_HMI_LEN;
	default:
		return 0u;
	}
}

uint16_t pg_crc16(const uint8_t *data, size_t len)
{
	uint16_t crc = CRC16_INIT;

	for (size_t i = 0; i < len; i++) {
		crc ^= (uint16_t)((uint16_t)data[i] << 8);
		for (uint8_t bit = 0; bit < 8u; bit++) {
			crc = (crc & 0x8000u) ? (uint16_t)((crc << 1) ^ CRC16_POLY) : (uint16_t)(crc << 1);
		}
	}
	return crc;
}

/* The connection id goes in ahead of the data, so a telegram meant for another
 * connection fails even when its own crc was right. */
static uint32_t crc32_bytes(uint32_t crc, const uint8_t *data, size_t len)
{
	for (size_t i = 0; i < len; i++) {
		crc ^= data[i];
		for (uint8_t bit = 0; bit < 8u; bit++) {
			crc = (crc & 1u) ? (crc >> 1) ^ 0xEDB88320u : crc >> 1;
		}
	}
	return crc;
}

static uint32_t crc32_conn(uint32_t conn_id, const uint8_t *data, size_t len)
{
	uint8_t id[4];
	uint32_t crc = 0xFFFFFFFFu;

	sys_put_le32(conn_id, id);
	crc = crc32_bytes(crc, id, sizeof(id));
	crc = crc32_bytes(crc, data, len);
	return crc ^ 0xFFFFFFFFu;
}

uint32_t pg_crc32_conn(uint32_t conn_id, const uint8_t *data, size_t len)
{
	return crc32_conn(conn_id, data, len);
}

bool pg_crc32_ok(uint32_t conn_id, const uint8_t *data, size_t len)
{
	if (len < 4u) {
		return false;
	}
	return pg_crc32_conn(conn_id, data, len - 4u) == sys_get_le32(&data[len - 4u]);
}

size_t pg_build(uint8_t *out, uint8_t dst, uint8_t src, uint8_t type, const uint8_t *payload, uint8_t len)
{
	uint16_t crc;

	out[0] = PG_SYNC;
	out[1] = dst;
	out[2] = src;
	out[3] = type;
	out[4] = len;
	for (uint8_t i = 0; i < len; i++) {
		out[5u + i] = payload[i];
	}
	crc = pg_crc16(&out[1], 4u + len);
	out[5u + len] = (uint8_t)(crc >> 8);
	out[6u + len] = (uint8_t)(crc & 0xFFu);
	return (size_t)PG_OVERHEAD + len;
}

bool pg_transport_ok(const uint8_t *frame, size_t len)
{
	if (len < PG_OVERHEAD || len != (size_t)PG_OVERHEAD + frame[4]) {
		return false;
	}
	return pg_crc16(&frame[1], len - 3u) == (uint16_t)(((uint16_t)frame[len - 2u] << 8) | frame[len - 1u]);
}

void pg_put16(uint8_t *p, uint16_t value)
{
	sys_put_le16(value, p);
}

void pg_put32(uint8_t *p, uint32_t value)
{
	sys_put_le32(value, p);
}

uint16_t pg_get16(const uint8_t *p)
{
	return sys_get_le16(p);
}

uint32_t pg_get32(const uint8_t *p)
{
	return sys_get_le32(p);
}