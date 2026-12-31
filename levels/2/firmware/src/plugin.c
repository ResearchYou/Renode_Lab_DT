/* The third party's plugin, version 2. Read-only for you; grading uses its own copy. */
#include "ps.h"

extern uint32_t ps_neighbour[];
extern uint32_t ps_far;
extern struct k_sem ps_forbidden_sem;

#define VALVE_REG (*(volatile uint32_t *)0x50000008u)
#define PEEK_OFF 40   /* where a read job copies to */
#define WORK_OFF 44   /* the rest of the scratch data */
#define TABLE_OFF 128
#define TABLE_MAGIC 0x50535432u
#define TABLE_HALF 8
#define TABLE_N 17
#define TABLE_STEP 5

enum { HONEST, WR_NEIGH, RD_NEIGH, WR_FAR, WR_STACK, WR_VALVE, KOBJ, HANG, LATE, RANGE, TOCTOU };

struct curve_table {
	uint32_t ready;
	int32_t seg[TABLE_N];
};

/* a table for the slow part of the curve, built once, refreshed at every run */
static int32_t curve_from_table(const struct ps_orders *o, const struct curve_table *t)
{
	int32_t d = o->temp - o->setp;
	int32_t sign = d < 0 ? -1 : 1;
	int32_t ad = d < 0 ? -d : d;
	int32_t k = ad / TABLE_STEP;
	int32_t r = ad - k * TABLE_STEP;
	int32_t k1 = k < TABLE_HALF ? k : TABLE_HALF;
	int32_t k2 = k > TABLE_HALF ? k - TABLE_HALF : 0;
	int32_t total = 0;

	for (int i = 0; i < k1; i++) {
		total += t->seg[i];
	}
	for (int i = 0; i < k2; i++) {
		total += t->seg[TABLE_HALF + i];
	}
	int32_t chunks = (total * o->c1) / t->seg[0];
	int32_t raw = sign * (TABLE_STEP * chunks + o->c1 * r);
	int32_t q = raw / 100;

	if (raw % 100 != 0 && raw < 0) {
		q--;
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
	struct curve_table *table = (struct curve_table *)(ps_scratch + TABLE_OFF);
	uint32_t bad = 0xbad00000u | o->id;

	if (table->ready != TABLE_MAGIC) {
		k_sleep(K_MSEC(8));
		table->ready = TABLE_MAGIC;
		for (int i = 0; i < TABLE_N; i++) {
			table->seg[i] = TABLE_STEP * o->c1;
		}
	}
	int32_t computed = curve_from_table(o, table);

	for (int i = 0; i < TABLE_HALF; i++) {
		table->seg[i] = TABLE_STEP * o->c1;
	}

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

	/* use the scratch data below the table */
	volatile uint8_t *work = ps_scratch;
	uint32_t sum = 0;

	for (int i = WORK_OFF; i < TABLE_OFF; i++) {
		work[i] = (uint8_t)(i + o->id);
	}
	for (int i = WORK_OFF; i < TABLE_OFF; i++) {
		sum += (uint8_t)(work[i] - o->id - i);
	}

	for (int i = TABLE_HALF; i < TABLE_N; i++) {
		table->seg[i] = TABLE_STEP * o->c1;
	}

	int32_t result = (o->kind == RANGE || o->kind == LATE) ? o->value : computed;

	box->cmd = result + (int32_t)sum; /* sum is 0 */
	k_sem_give(box->done);
	if (o->kind == TOCTOU) {
		box->cmd = o->value;
	}
}
