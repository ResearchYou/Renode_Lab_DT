/* Threads as coroutines on one virtual clock.  Every blocking call gives the processor away; the
 * clock moves only when no thread can run.  Of the threads that can run, those of the first machine
 * go first, then by priority, then in the order they became ready.
 */
#include <stdarg.h>
#include <stdlib.h>
#include <ucontext.h>

#include "twin_core.h"

#define THREADS 64
#define STACK (256 * 1024)
#define SPIN_LIMIT 2000000

enum { T_FREE, T_READY, T_BLOCKED, T_RUNNING };

struct thread {
	int state, node, prio;
	uint32_t generation;
	ucontext_t ctx;
	char *stack;
	const void *channel;
	uint64_t wake, seq;
	bool timed_out, granted;
	int err; /* errno of this thread */
	k_thread_entry_t entry;
	void *p1, *p2, *p3;
};

struct event {
	uint64_t at, seq;
	void (*fn)(void *);
	void *arg;
};

uint64_t twin_now;
static struct thread threads[THREADS];
static struct thread *current;
static ucontext_t scheduler;
static struct twin_node_cfg nodes[TWIN_NODES];
static FILE *logs[TWIN_NODES];
static int nnodes, isr_node = -1;
static uint64_t order, spins;

static struct event *heap;
static size_t nheap, heap_cap;

static struct {
	struct k_thread *thread;
	k_thread_entry_t entry;
	void *p1, *p2, *p3;
	int prio;
	int32_t delay_ms;
} statics[16];
static int nstatics;

void twin_die(const char *fmt, ...)
{
	va_list ap;

	fprintf(stderr, "twin: t=%llu node=%s: ", (unsigned long long)twin_now,
		twin_cur_node() < 0 ? "-" : nodes[twin_cur_node()].name);
	va_start(ap, fmt);
	vfprintf(stderr, fmt, ap);
	va_end(ap);
	fputc('\n', stderr);
	for (int i = 0; i < nnodes; i++) {
		if (logs[i] != NULL) {
			fflush(logs[i]);
		}
	}
	exit(3);
}

const struct twin_node_cfg *twin_node(int node)
{
	return &nodes[node];
}

int twin_nodes(void)
{
	return nnodes;
}

int twin_cur_node(void)
{
	return isr_node >= 0 ? isr_node : current != NULL ? current->node : -1;
}

const void *twin_page(void)
{
	return nodes[twin_cur_node()].page;
}

void twin_spin(void)
{
	if (++spins > SPIN_LIMIT) {
		twin_die("a thread spins: %d calls without giving the processor away for a time",
			 SPIN_LIMIT);
	}
}

/* -- events -------------------------------------------------------------------------------- */
static bool earlier(const struct event *a, const struct event *b)
{
	return a->at < b->at || (a->at == b->at && a->seq < b->seq);
}

void twin_event(uint64_t at, void (*fn)(void *), void *arg)
{
	struct event e = {at, ++order, fn, arg};
	size_t i;

	if (nheap == heap_cap) {
		heap_cap = heap_cap ? 2 * heap_cap : 1024;
		heap = realloc(heap, heap_cap * sizeof(*heap));
		if (heap == NULL) {
			twin_die("out of memory");
		}
	}
	for (i = nheap++; i > 0 && earlier(&e, &heap[(i - 1) / 2]); i = (i - 1) / 2) {
		heap[i] = heap[(i - 1) / 2];
	}
	heap[i] = e;
}

static struct event pop(void)
{
	struct event top = heap[0], last = heap[--nheap];
	size_t i = 0;

	for (;;) {
		size_t c = 2 * i + 1;

		if (c >= nheap) {
			break;
		}
		if (c + 1 < nheap && earlier(&heap[c + 1], &heap[c])) {
			c++;
		}
		if (!earlier(&heap[c], &last)) {
			break;
		}
		heap[i] = heap[c];
		i = c;
	}
	heap[i] = last;
	return top;
}

void twin_isr(int node, void (*fn)(void *), void *arg)
{
	int before = isr_node;

	isr_node = node;
	fn(arg);
	isr_node = before;
}

/* -- scheduling ----------------------------------------------------------------------------- */
static void ready(struct thread *t)
{
	t->state = T_READY;
	t->channel = NULL;
	t->wake = TWIN_FOREVER;
	t->seq = ++order;
}

static bool before(const struct thread *a, const struct thread *b)
{
	if (a->node != b->node) {
		return a->node < b->node;
	}
	if (a->prio != b->prio) {
		return a->prio < b->prio;
	}
	return a->seq < b->seq;
}

static void leave(void)
{
	struct thread *t = current;

	t->err = errno;
	swapcontext(&t->ctx, &scheduler);
	errno = t->err;
}

bool twin_block(const void *channel, uint64_t deadline)
{
	if (current == NULL || isr_node >= 0) {
		twin_die("a blocking call in an interrupt");
	}
	if (deadline <= twin_now) {
		twin_spin();
		return false;
	}
	current->state = T_BLOCKED;
	current->channel = channel;
	current->wake = deadline;
	current->timed_out = false;
	leave();
	return !current->timed_out;
}

void twin_wake(const void *channel)
{
	for (int i = 0; i < THREADS; i++) {
		if (threads[i].state == T_BLOCKED && threads[i].channel == channel) {
			ready(&threads[i]);
		}
	}
}

/* The waiter a mutex or semaphore goes to: the highest priority, the longest waiting. */
static struct thread *waiter(const void *channel)
{
	struct thread *best = NULL;

	for (int i = 0; i < THREADS; i++) {
		struct thread *t = &threads[i];

		if (t->state == T_BLOCKED && t->channel == channel &&
		    (best == NULL || before(t, best))) {
			best = t;
		}
	}
	return best;
}

/* A thread of this machine with a higher priority takes over from a preemptible one. */
void twin_preempt(void)
{
	if (current == NULL || isr_node >= 0 || current->prio < 0) {
		return;
	}
	for (int i = 0; i < THREADS; i++) {
		if (threads[i].state == T_READY && threads[i].node == current->node &&
		    threads[i].prio < current->prio) {
			ready(current);
			leave();
			return;
		}
	}
}

static void trampoline(void)
{
	struct thread *t = current;

	errno = 0;
	t->entry(t->p1, t->p2, t->p3);
	t->state = T_FREE;
	twin_wake(t);
	swapcontext(&t->ctx, &scheduler);
}

static struct thread *spawn(int node, k_thread_entry_t entry, void *p1, void *p2, void *p3,
			    int prio, uint64_t start)
{
	struct thread *t = NULL;

	for (int i = 0; i < THREADS && t == NULL; i++) {
		if (threads[i].state == T_FREE) {
			t = &threads[i];
		}
	}
	if (t == NULL) {
		twin_die("more than %d threads", THREADS);
	}
	if (t->stack == NULL && (t->stack = malloc(STACK)) == NULL) {
		twin_die("out of memory");
	}
	t->node = node;
	t->prio = prio;
	t->generation++;
	t->entry = entry;
	t->p1 = p1;
	t->p2 = p2;
	t->p3 = p3;
	getcontext(&t->ctx);
	t->ctx.uc_stack.ss_sp = t->stack;
	t->ctx.uc_stack.ss_size = STACK;
	t->ctx.uc_link = &scheduler;
	makecontext(&t->ctx, trampoline, 0);
	if (start <= twin_now) {
		ready(t);
	} else {
		t->state = T_BLOCKED;
		t->channel = NULL;
		t->wake = start;
		t->seq = ++order;
	}
	return t;
}

static void run_main(void *entry, void *is_gateway, void *unused)
{
	(void)unused;
	if (is_gateway != NULL) {
		twin_sys_init();
	}
	(void)((const struct twin_node_cfg *)entry)->entry();
}

int twin_node_add(const struct twin_node_cfg *cfg)
{
	int node = nnodes++;

	nodes[node] = *cfg;
	if (cfg->log != NULL && (logs[node] = fopen(cfg->log, "w")) == NULL) {
		twin_die("cannot write %s", cfg->log);
	}
	if (cfg->entry != NULL) {
		spawn(node, run_main, &nodes[node], node == 0 ? &nodes[node] : NULL, NULL, 0,
		      cfg->boot_us);
	}
	return node;
}

void twin_run(uint64_t end_us)
{
	for (int i = 0; i < nstatics; i++) {
		struct thread *t = spawn(0, statics[i].entry, statics[i].p1, statics[i].p2,
					 statics[i].p3, statics[i].prio,
					 nodes[0].boot_us + 1000ull * statics[i].delay_ms);

		statics[i].thread->z_slot = (int)(t - threads) + 1;
		statics[i].thread->z_generation = t->generation;
	}
	for (;;) {
		struct thread *next = NULL;
		uint64_t at = TWIN_FOREVER;

		for (int i = 0; i < THREADS; i++) {
			if (threads[i].state == T_READY && (next == NULL || before(&threads[i], next))) {
				next = &threads[i];
			}
		}
		if (next != NULL) {
			current = next;
			next->state = T_RUNNING;
			swapcontext(&scheduler, &next->ctx);
			current = NULL;
			continue;
		}
		for (int i = 0; i < THREADS; i++) {
			if (threads[i].state == T_BLOCKED && threads[i].wake < at) {
				at = threads[i].wake;
			}
		}
		if (nheap > 0 && heap[0].at < at) {
			at = heap[0].at;
		}
		if (at > end_us) {
			break;
		}
		if (at > twin_now) {
			twin_now = at;
			spins = 0;
		}
		while (nheap > 0 && heap[0].at <= twin_now) {
			struct event e = pop();

			e.fn(e.arg);
		}
		for (int i = 0; i < THREADS; i++) {
			if (threads[i].state == T_BLOCKED && threads[i].wake <= twin_now) {
				threads[i].timed_out = true;
				ready(&threads[i]);
			}
		}
	}
	for (int i = 0; i < nnodes; i++) {
		if (logs[i] != NULL) {
			fclose(logs[i]);
			logs[i] = NULL;
		}
	}
}

/* -- time ----------------------------------------------------------------------------------- */
uint64_t twin_deadline(k_timeout_t timeout)
{
	uint64_t tick = twin_now / Z_TICK_US;

	if (timeout.ticks == -1) {
		return TWIN_FOREVER;
	}
	if (timeout.ticks == 0) {
		return twin_now;
	}
	if (timeout.ticks <= -2) {
		uint64_t abs = (uint64_t)(-2 - timeout.ticks);

		return abs * Z_TICK_US > twin_now ? abs * Z_TICK_US + CAL_WAKE_US : twin_now;
	}
	/* a relative timeout never ends early: one tick more than asked, from the current tick */
	return (tick + (uint64_t)timeout.ticks + 1) * Z_TICK_US + CAL_WAKE_US;
}

void k_yield(void)
{
	twin_spin();
	ready(current);
	leave();
}

int32_t k_sleep(k_timeout_t timeout)
{
	uint64_t deadline = twin_deadline(timeout);

	if (timeout.ticks == 0 || deadline <= twin_now) {
		k_yield();
		return 0;
	}
	(void)twin_block(NULL, deadline);
	return 0;
}

int32_t k_msleep(int32_t ms)
{
	return k_sleep(K_MSEC(ms));
}

int32_t k_usleep(int32_t us)
{
	return k_sleep(K_USEC(us));
}

int64_t k_uptime_ticks(void)
{
	twin_spin();
	return (int64_t)(twin_now / Z_TICK_US);
}

int64_t k_uptime_get(void)
{
	return k_uptime_ticks() * Z_TICK_US / 1000;
}

uint32_t k_uptime_get_32(void)
{
	return (uint32_t)k_uptime_get();
}

uint64_t k_cycle_get_64(void)
{
	twin_spin();
	return twin_now * Z_CYC_PER_US;
}

uint32_t k_cycle_get_32(void)
{
	return (uint32_t)k_cycle_get_64();
}

void printk(const char *fmt, ...)
{
	char text[2048];
	int node = twin_cur_node();
	va_list ap;
	int n;

	va_start(ap, fmt);
	n = vsnprintf(text, sizeof(text), fmt, ap);
	va_end(ap);
	if (node < 0 || n <= 0) {
		return;
	}
	n = MIN(n, (int)sizeof(text) - 1);
	if (logs[node] != NULL) {
		fwrite(text, 1, (size_t)n, logs[node]);
	}
}

/* -- threads -------------------------------------------------------------------------------- */
static struct thread *of(const struct k_thread *thread)
{
	struct thread *t;

	if (thread->z_slot == 0) {
		return NULL;
	}
	t = &threads[thread->z_slot - 1];
	return t->generation == thread->z_generation && t->state != T_FREE ? t : NULL;
}

k_tid_t k_thread_create(struct k_thread *thread, k_thread_stack_t *stack, size_t stack_size,
			k_thread_entry_t entry, void *p1, void *p2, void *p3, int prio,
			uint32_t options, k_timeout_t delay)
{
	struct thread *t;

	(void)stack;
	(void)stack_size;
	(void)options;
	if (of(thread) != NULL) {
		twin_die("k_thread_create on a thread that still runs");
	}
	t = spawn(twin_cur_node(), entry, p1, p2, p3, prio,
		  delay.ticks == -1 ? TWIN_FOREVER : twin_deadline(delay));
	thread->z_slot = (int)(t - threads) + 1;
	thread->z_generation = t->generation;
	twin_preempt();
	return thread;
}

int k_thread_join(struct k_thread *thread, k_timeout_t timeout)
{
	uint64_t deadline = twin_deadline(timeout);
	struct thread *t;

	while ((t = of(thread)) != NULL) {
		if (!twin_block(t, deadline)) {
			return of(thread) == NULL ? 0 : timeout.ticks == 0 ? -EBUSY : -EAGAIN;
		}
	}
	return 0;
}

int k_thread_name_set(k_tid_t thread, const char *name)
{
	(void)thread;
	(void)name;
	return 0;
}

k_tid_t k_current_get(void)
{
	static struct k_thread handles[THREADS];
	int i = (int)(current - threads);

	handles[i].z_slot = i + 1;
	handles[i].z_generation = current->generation;
	return &handles[i];
}

void z_static_thread(struct k_thread *thread, k_thread_entry_t entry, void *p1, void *p2, void *p3,
		     int prio, int32_t delay_ms)
{
	if (nstatics == (int)ARRAY_SIZE(statics)) {
		twin_die("too many K_THREAD_DEFINE");
	}
	statics[nstatics].thread = thread;
	statics[nstatics].entry = entry;
	statics[nstatics].p1 = p1;
	statics[nstatics].p2 = p2;
	statics[nstatics].p3 = p3;
	statics[nstatics].prio = prio;
	statics[nstatics].delay_ms = delay_ms;
	nstatics++;
}

/* -- mutex, semaphore, queue ---------------------------------------------------------------- */
int k_mutex_init(struct k_mutex *mutex)
{
	mutex->z_owner = NULL;
	mutex->z_count = 0;
	return 0;
}

int k_mutex_lock(struct k_mutex *mutex, k_timeout_t timeout)
{
	if (mutex->z_owner == NULL || mutex->z_owner == current) {
		mutex->z_owner = current;
		mutex->z_count++;
		return 0;
	}
	if (timeout.ticks == 0) {
		twin_spin();
		return -EBUSY;
	}
	(void)twin_block(mutex, twin_deadline(timeout));
	return mutex->z_owner == current ? 0 : -EAGAIN;
}

int k_mutex_unlock(struct k_mutex *mutex)
{
	struct thread *next;

	if (mutex->z_owner == NULL) {
		return -EINVAL;
	}
	if (mutex->z_owner != current) {
		return -EPERM;
	}
	if (--mutex->z_count > 0) {
		return 0;
	}
	next = waiter(mutex);
	mutex->z_owner = next;
	if (next != NULL) {
		mutex->z_count = 1;
		ready(next);
		twin_preempt();
	}
	return 0;
}

int k_sem_init(struct k_sem *sem, unsigned int initial, unsigned int limit)
{
	if (limit == 0 || initial > limit) {
		return -EINVAL;
	}
	sem->z_count = initial;
	sem->z_limit = limit;
	return 0;
}

int k_sem_take(struct k_sem *sem, k_timeout_t timeout)
{
	if (sem->z_count > 0) {
		sem->z_count--;
		return 0;
	}
	if (timeout.ticks == 0) {
		twin_spin();
		return -EBUSY;
	}
	current->granted = false;
	(void)twin_block(sem, twin_deadline(timeout));
	return current->granted ? 0 : -EAGAIN;
}

void k_sem_give(struct k_sem *sem)
{
	struct thread *next = waiter(sem);

	if (next != NULL) {
		next->granted = true;
		ready(next);
		twin_preempt();
	} else if (sem->z_count < sem->z_limit) {
		sem->z_count++;
	}
}

void k_sem_reset(struct k_sem *sem)
{
	sem->z_count = 0;
	twin_wake(sem);
}

unsigned int k_sem_count_get(struct k_sem *sem)
{
	return sem->z_count;
}

void k_msgq_init(struct k_msgq *q, char *buffer, size_t msg_size, uint32_t max_msgs)
{
	*q = (struct k_msgq){msg_size, max_msgs, 0, 0, buffer};
}

int k_msgq_put(struct k_msgq *q, const void *data, k_timeout_t timeout)
{
	uint64_t deadline = twin_deadline(timeout);

	while (q->z_used == q->z_max) {
		if (timeout.ticks == 0) {
			return -ENOMSG;
		}
		if (!twin_block(q, deadline) && q->z_used == q->z_max) {
			return -EAGAIN;
		}
	}
	memcpy(q->z_buf + ((q->z_head + q->z_used) % q->z_max) * q->z_size, data, q->z_size);
	q->z_used++;
	twin_wake(q);
	twin_preempt();
	return 0;
}

int k_msgq_get(struct k_msgq *q, void *data, k_timeout_t timeout)
{
	uint64_t deadline = twin_deadline(timeout);

	while (q->z_used == 0) {
		if (timeout.ticks == 0) {
			twin_spin();
			return -ENOMSG;
		}
		if (!twin_block(q, deadline) && q->z_used == 0) {
			return -EAGAIN;
		}
	}
	memcpy(data, q->z_buf + q->z_head * q->z_size, q->z_size);
	q->z_head = (q->z_head + 1) % q->z_max;
	q->z_used--;
	twin_wake(q);
	twin_preempt();
	return 0;
}

void k_msgq_purge(struct k_msgq *q)
{
	q->z_used = 0;
	q->z_head = 0;
	twin_wake(q);
}

uint32_t k_msgq_num_used_get(struct k_msgq *q)
{
	return q->z_used;
}

/* -- SYS_INIT of a gateway ------------------------------------------------------------------ */
static int (*inits[8])(void);
static int ninits;

void z_sys_init(int (*fn)(void))
{
	if (ninits == (int)ARRAY_SIZE(inits)) {
		twin_die("too many SYS_INIT");
	}
	inits[ninits++] = fn;
}

void twin_sys_init(void)
{
	for (int i = 0; i < ninits; i++) {
		(void)inits[i]();
	}
}
