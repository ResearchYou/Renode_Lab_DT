/* The host side of a lock firmware: registers go to the Python front, basic blocks are counted. */
#include <stdint.h>

static uint32_t (*on_read)(uint32_t);
static void (*on_write)(uint32_t, uint32_t);
static uint64_t blocks;

void twin_connect(uint32_t (*read)(uint32_t), void (*write)(uint32_t, uint32_t))
{
	on_read = read;
	on_write = write;
}
uint64_t twin_blocks(void) { return blocks; }
void __sanitizer_cov_trace_pc(void) { blocks++; }
uint32_t hub_read(uint32_t reg) { return on_read(reg); }
void hub_write(uint32_t reg, uint32_t value) { on_write(reg, value); }
void twin_wait_us(uint32_t us) { blocks += 64u * (uint64_t)us; }
