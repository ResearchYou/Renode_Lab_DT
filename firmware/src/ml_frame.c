/* MeterLink: the frame codec. Yours to write; this stub builds and does nothing.
 *
 * Pure functions: no clock, no wire, no kernel calls.
 *   ml_fcs        CRC-16/X-25 over the bytes (start 0xFFFF, final XOR 0xFFFF)
 *   ml_build      writes a whole frame into out and returns its length
 *   ml_rx_byte    takes one received byte; true when out holds a whole good frame
 *   ml_may_send   level 2: may a sender with these numbers send one more frame
 *   ml_acked      level 2: how many frames an N(R) newly acknowledges
 */
#include <meterlink.h>

uint16_t ml_fcs(const uint8_t *p, size_t n)
{
	ARG_UNUSED(p);
	ARG_UNUSED(n);
	return 0;
}

size_t ml_build(uint8_t *out, uint8_t addr, uint8_t ctrl, const uint8_t *info, size_t len)
{
	ARG_UNUSED(out);
	ARG_UNUSED(addr);
	ARG_UNUSED(ctrl);
	ARG_UNUSED(info);
	ARG_UNUSED(len);
	return 0;
}

bool ml_rx_byte(struct ml_rx *rx, uint8_t byte, struct ml_frame *out)
{
	ARG_UNUSED(rx);
	ARG_UNUSED(byte);
	ARG_UNUSED(out);
	return false;
}

bool ml_may_send(uint8_t vs, uint8_t va, uint8_t window)
{
	ARG_UNUSED(vs);
	ARG_UNUSED(va);
	ARG_UNUSED(window);
	return false;
}

uint8_t ml_acked(uint8_t nr, uint8_t va, uint8_t vs)
{
	ARG_UNUSED(nr);
	ARG_UNUSED(va);
	ARG_UNUSED(vs);
	return 0;
}