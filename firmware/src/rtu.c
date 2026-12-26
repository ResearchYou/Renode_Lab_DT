/* TODO: Modbus RTU framing and the reply receiver. See rtu.h and the statement. */
#include "rtu.h"

uint16_t crc16_modbus(const uint8_t *p, size_t n)
{
	(void)p;
	(void)n;
	return 0;
}

size_t rtu_build(uint8_t *out, uint8_t unit, const uint8_t *pdu, size_t n)
{
	(void)out;
	(void)unit;
	(void)pdu;
	(void)n;
	return 0;
}

void rtu_rx_byte(struct rtu_rx *r, uint8_t byte, uint32_t t_us)
{
	(void)r;
	(void)byte;
	(void)t_us;
}

bool rtu_rx_done(struct rtu_rx *r, uint32_t now_us)
{
	(void)r;
	(void)now_us;
	return false;
}

int rtu_check(const uint8_t *f, size_t n, uint8_t unit, uint8_t function)
{
	(void)f;
	(void)n;
	(void)unit;
	(void)function;
	return -1;
}
