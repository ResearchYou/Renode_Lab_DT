/* MeterLink: the frame codec. Yours to write; this stub builds and does nothing.
 *
 * Pure functions: no clock, no wire, no kernel calls.
 *   ml_fcs(p, n)               the check over n bytes (CRC-16/X-25: start 0xFFFF, final XOR 0xFFFF)
 *   ml_build(out, ...)         writes the whole frame, both flags included, into out; returns its length
 *   ml_rx_byte(rx, byte, out)  takes the next byte from the line; true when that byte completes a
 *                              good frame, which is then in out, whatever its address: you compare
 *                              the address in ml_run
 *   ml_may_send(vs, va, window)  true when fewer than window frames are unacknowledged; vs is the
 *                              next send number, va the oldest unacknowledged one, both 0 to 7
 *   ml_acked(nr, va, vs)       how many frames the receive number nr newly acknowledges; 0 when nr
 *                              is a number that was never sent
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