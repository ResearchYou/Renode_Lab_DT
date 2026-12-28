/* TurnKeeper: the frame codec. Yours to write; this stub builds and does nothing. */
#include <turnkeeper.h>

uint8_t tk_header_crc(const uint8_t *p, size_t n)
{
	ARG_UNUSED(p);
	ARG_UNUSED(n);
	return 0;
}

uint16_t tk_data_crc(const uint8_t *p, size_t n)
{
	ARG_UNUSED(p);
	ARG_UNUSED(n);
	return 0;
}

size_t tk_frame_build(uint8_t *out, uint8_t type, uint8_t dst, uint8_t src, const uint8_t *data, size_t len)
{
	ARG_UNUSED(out);
	ARG_UNUSED(type);
	ARG_UNUSED(dst);
	ARG_UNUSED(src);
	ARG_UNUSED(data);
	ARG_UNUSED(len);
	return 0;
}

bool tk_rx_byte(struct tk_rx *rx, uint8_t byte, uint32_t t_us, struct tk_frame *out)
{
	ARG_UNUSED(rx);
	ARG_UNUSED(byte);
	ARG_UNUSED(t_us);
	ARG_UNUSED(out);
	return false;
}

uint8_t tk_next_address(uint8_t a, uint8_t self)
{
	ARG_UNUSED(a);
	ARG_UNUSED(self);
	return 0xFF;
}

uint32_t tk_slot_us(uint8_t self)
{
	ARG_UNUSED(self);
	return 0;
}
