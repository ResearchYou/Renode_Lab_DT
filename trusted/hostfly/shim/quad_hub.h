/* The real datasheet header with its two register accessors sent to the simulated hub. */
#ifndef HOSTFLY_QUAD_HUB_H
#define HOSTFLY_QUAD_HUB_H
#define quad_hub_read quad_hub_read_mmio
#define quad_hub_write quad_hub_write_mmio
#include_next "quad_hub.h"
#undef quad_hub_read
#undef quad_hub_write
uint32_t quad_hub_read(uint32_t offset);
void quad_hub_write(uint32_t offset, uint32_t value);
#endif
