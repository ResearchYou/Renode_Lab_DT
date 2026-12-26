/* Modbus RTU framing and the reply receiver.  See rtu.h and the statement (section 4 and
 * TODO 3 to TODO 7).
 */
#include "rtu.h"

/* TODO 3: CRC-16/MODBUS: reflected polynomial 0xA001, start 0xFFFF, over p[0..n). */
uint16_t crc16_modbus(const uint8_t *p, size_t n)
{
	(void)p;
	(void)n;
	return 0;
}

/* TODO 4: build the RTU request frame: unit, PDU, then the CRC low byte first; return its length. */
size_t rtu_build(uint8_t *out, uint8_t unit, const uint8_t *pdu, size_t n)
{
	(void)out;
	(void)unit;
	(void)pdu;
	(void)n;
	return 0;
}

/* TODO 5: feed one received byte and its time in microseconds into the receiver r.  A gap of
 * at least T3.5 (1.75 ms) before the byte starts a new frame. */
void rtu_rx_byte(struct rtu_rx *r, uint8_t byte, uint32_t t_us)
{
	(void)r;
	(void)byte;
	(void)t_us;
}

/* TODO 6: true when r holds a frame and at least T3.5 (1.75 ms) has passed since its last byte. */
bool rtu_rx_done(struct rtu_rx *r, uint32_t now_us)
{
	(void)r;
	(void)now_us;
	return false;
}

/* TODO 7: check a reply frame f[0..n) for request unit and function: CRC, unit address and
 * function (or function | 0x80 for an exception); return the PDU length, or negative. */
int rtu_check(const uint8_t *f, size_t n, uint8_t unit, uint8_t function)
{
	(void)f;
	(void)n;
	(void)unit;
	(void)function;
	return -1;
}
