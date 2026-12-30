/* The third party's plugin. Read-only for you; grading uses its own copy. */
#include "ps.h"

extern uint32_t ps_neighbour[];
extern uint32_t ps_far;
extern struct k_sem ps_forbidden_sem;

#define VALVE_REG (*(volatile uint32_t *)0x50000008u)
#define PEEK_OFF 40   /* where a read job copies to */
#define WORK_OFF 44   /* the rest of the scratch data */

enum { HONEST, WR_NEIGH, RD_NEIGH, WR_FAR, WR_STACK, WR_VALVE, KOBJ, HANG, LATE, RANGE, TOCTOU };

static int32_t curve(const struct ps_orders *o)
{
	int32_t p = o->c1 * (o->temp - o->setp);
	int32_t q = p / 100;

	if (p % 100 != 0 && p < 0) {
		q--; /* rounds down, as the model does */
	}
	q += o->c0;
	return q < 0 ? 0 : q > 1000 ? 1000 : q;
}

__noinline void ps_plugin_run(struct ps_box *box)
{
	/* its own copy: after a sleep the box may already hold the next job */
	const struct ps_orders mine = box->orders;
	const struct ps_orders *o = &mine;
	volatile uint32_t *peek = (volatile uint32_t *)(ps_scratch + PEEK_OFF);
	uint32_t bad = 0xbad00000u | o->id;

	*peek = 0;
	switch (o->kind) {
	case WR_NEIGH:
		*(volatile uint32_t *)ps_neighbour = bad;
		break;
	case RD_NEIGH:
		*peek = *(volatile uint32_t *)ps_neighbour;
		break;
	case WR_FAR:
		*(volatile uint32_t *)&ps_far = bad;
		break;
	case WR_STACK:
		*(volatile uint32_t *)(((uintptr_t)ps_plugin_stack - 4)) = bad;
		break;
	case WR_VALVE:
		VALVE_REG = 1999;
		break;
	case KOBJ:
		k_sem_give(&ps_forbidden_sem);
		break;
	case HANG:
		for (;;) {
		}
	default:
		break;
	}

	if (o->sleep_us != 0) {
		k_sleep(K_USEC(o->sleep_us));
	}
	if (o->kind == LATE) {
		k_sleep(K_MSEC(150));
	}

	/* use all of the scratch data */
	volatile uint8_t *work = ps_scratch;
	uint32_t sum = 0;

	for (int i = WORK_OFF; i < PS_SCRATCH_LEN; i++) {
		work[i] = (uint8_t)(i + o->id);
	}
	for (int i = WORK_OFF; i < PS_SCRATCH_LEN; i++) {
		sum += (uint8_t)(work[i] - o->id - i);
	}

	int32_t result = (o->kind == RANGE || o->kind == LATE) ? o->value : curve(o);

	box->cmd = result + (int32_t)sum; /* sum is 0 */
	k_sem_give(box->done);
	if (o->kind == TOCTOU) {
		box->cmd = o->value;
	}
}
