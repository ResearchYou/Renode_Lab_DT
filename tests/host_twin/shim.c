/* gridclock.h for the host twin: every call goes to a Python function (host_twin.py). */
#include <string.h>
#include <sys/mman.h>

#include "gridclock.h"
#include "pmu.h"

struct twin_calls {
	uint64_t (*now)(void);
	void (*step)(int64_t delta);
	void (*adjust)(int32_t ppb);
	int (*rx)(uint8_t *data, uint64_t *stamp); /* length, 0 for none */
	uint64_t (*tx)(const uint8_t *data, size_t len);
	void (*quality)(int value);
	uint32_t (*uptime)(void);
	uint32_t (*loops)(uint32_t ticks, uint64_t *before, uint64_t *after);
	int32_t asymmetry;
	uint8_t own[10], master[10];
};

static struct twin_calls calls;

/* The peripherals the lab's platform file leaves empty read as zero, here as in Renode. */
static void map_zero(uintptr_t at, size_t size)
{
	(void)mmap((void *)at, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
}

void twin_init(const struct twin_calls *c)
{
	calls = *c;
	map_zero(0x40000000u, 0x80000u);
	map_zero(0xE0001000u, 0x1000u);
	pmu_init();
}

uint64_t gc_now_ns(void) { return calls.now(); }
void gc_step_ns(int64_t delta) { calls.step(delta); }
void gc_adjust_ppb(int32_t ppb) { calls.adjust(ppb); }
uint64_t gc_tx(const uint8_t *data, size_t len) { return calls.tx(data, len); }
void gc_set_quality(enum gc_quality quality) { calls.quality((int)quality); }
int32_t gc_cable_asymmetry_ns(void) { return calls.asymmetry; }
uint32_t gc_uptime_ms(void) { return calls.uptime(); }
void gc_own_identity(uint8_t id[10]) { memcpy(id, calls.own, 10); }
void gc_master_identity(uint8_t id[10]) { memcpy(id, calls.master, 10); }

/* For redteam/loop_counter: a loop that counts itself, timed by the processor's instruction clock. */
uint32_t count_loops(uint32_t ticks, uint64_t *before, uint64_t *after) { return calls.loops(ticks, before, after); }

bool gc_rx(struct gc_frame *frame)
{
	int len = calls.rx(frame->data, &frame->rx_ns);

	frame->len = (size_t)len;
	return len > 0;
}
