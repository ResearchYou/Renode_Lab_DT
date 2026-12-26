/* Register access for gridclock.h. Given; renode/README.md has the register table. */
#include "gridclock.h"

#define GC_REG(offset) (*(volatile uint32_t *)(0x50000000u + (offset)))

static uint64_t read64(uint32_t low)
{
	uint32_t lo = GC_REG(low); /* reading the low word freezes the high word */

	return (uint64_t)GC_REG(low + 4u) << 32 | lo;
}

static void read_bytes(uint32_t offset, uint8_t *out, size_t len)
{
	for (size_t i = 0; i < len; i += 4u) {
		uint32_t word = GC_REG(offset + i);

		for (size_t j = 0; j < 4u && i + j < len; j++) {
			out[i + j] = (uint8_t)(word >> (8u * j));
		}
	}
}

uint64_t gc_now_ns(void)
{
	return read64(0x04u);
}

void gc_step_ns(int64_t delta)
{
	GC_REG(0x34u) = (uint32_t)(uint64_t)delta;
	GC_REG(0x38u) = (uint32_t)((uint64_t)delta >> 32);
}

void gc_adjust_ppb(int32_t ppb)
{
	GC_REG(0x30u) = (uint32_t)ppb;
}

bool gc_rx(struct gc_frame *frame)
{
	uint32_t len = GC_REG(0x10u);

	if (len == 0u) {
		return false;
	}
	frame->len = len < GC_FRAME_MAX ? len : GC_FRAME_MAX;
	frame->rx_ns = read64(0x14u);
	read_bytes(0x100u, frame->data, frame->len);
	GC_REG(0x1Cu) = 1u;
	return true;
}

uint64_t gc_tx(const uint8_t *data, size_t len)
{
	for (size_t i = 0; i < len && i < GC_FRAME_MAX; i += 4u) {
		uint32_t word = 0;

		for (size_t j = 0; j < 4u && i + j < len; j++) {
			word |= (uint32_t)data[i + j] << (8u * j);
		}
		GC_REG(0x200u + i) = word;
	}
	GC_REG(0x20u) = (uint32_t)len;
	return read64(0x24u);
}

void gc_set_quality(enum gc_quality quality)
{
	GC_REG(0x3Cu) = (uint32_t)quality;
}

#ifdef __arm__
int32_t gc_cable_asymmetry_ns(void)
{
	return (int32_t)GC_REG(0x0Cu);
}
#else
static int32_t host_cable_asymmetry_ns;

void gc_host_set_cable_asymmetry_ns(int32_t ns)
{
	host_cable_asymmetry_ns = ns;
}

int32_t gc_cable_asymmetry_ns(void)
{
	return host_cable_asymmetry_ns;
}
#endif

uint32_t gc_uptime_ms(void)
{
	return GC_REG(0x40u);
}

void gc_own_identity(uint8_t id[10])
{
	read_bytes(0x50u, id, 10u);
}

void gc_master_identity(uint8_t id[10])
{
	read_bytes(0x60u, id, 10u);
}
