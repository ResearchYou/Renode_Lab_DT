/* Closed-loop host simulation of one PressGuard segment (see README.md in this directory).
 *
 * Every node program (the trusted main.c files and the channel firmware's main.c) is compiled
 * unchanged into its own shared object against zshim/ and runs here as coroutines on one
 * virtual clock. This file provides the kernel calls, the UART hubs and the flash words.
 *
 *     hostsim CONFIG      lines: node NAME SO ROLE LOG | word NAME ADDR VALUE |
 *                                hub NAME.LINK NAME.LINK ... | boot NAME US | halt NAME US | run US
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <ucontext.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>

#define QUANTUM_US 100
#define TICK_US 500
#define MAXN 6
#define MAXT 8
#define PORTS 7 /* index = UART number; 0 unused, 2 is the console */
#define STACK (256 * 1024)
#define FIFO 65536
#define FLASH 0x080E0000ul
#define FLASH_LEN 0x20000ul

const struct device hs_dev_usart1 = {1}, hs_dev_usart2 = {2}, hs_dev_usart3 = {3}, hs_dev_uart4 = {4}, hs_dev_uart5 = {5},
                    hs_dev_usart6 = {6};

struct co {
    ucontext_t ctx;
    k_thread_entry_t fn;
    void *a, *b, *c;
    int64_t wake;
    struct k_msgq *waitq;
    bool done;
};
struct tmr {
    struct k_timer *t;
    int64_t next, period;
};
struct port {
    uint8_t fifo[FIFO];
    int64_t at[FIFO];
    uint32_t head, tail, vis; /* bytes tail..vis have arrived */
    uart_irq_callback_user_data_t cb;
    void *user;
    bool en;
    int hub;
};
struct node {
    char name[8];
    void *so;
    uint32_t role;
    FILE *log;
    struct co co[MAXT];
    int nco;
    struct tmr tm[4];
    int ntm;
    struct k_work *wq[16];
    int nwq;
    struct port port[PORTS];
    int64_t halt, boot;
    bool up;
};
static struct node nodes[MAXN];
static int nn;
static struct node *cur;
static struct co *curco;
static ucontext_t sched;
static int64_t now;

static int64_t tick_up(int64_t us) /* a sleep ends on a tick, at least us from now */
{
    int64_t t = now + us;

    return ((t + TICK_US - 1) / TICK_US) * TICK_US;
}

static void tramp(void)
{
    struct co *c = curco;

    c->fn(c->a, c->b, c->c);
    c->done = true;
    swapcontext(&c->ctx, &sched);
}

k_tid_t hs_thread_create(k_thread_entry_t fn, void *a, void *b, void *c, k_timeout_t delay)
{
    struct co *co = &cur->co[cur->nco++];

    if (cur->nco > MAXT) {
        fprintf(stderr, "hostsim: too many threads\n");
        exit(3);
    }
    *co = (struct co){.fn = fn, .a = a, .b = b, .c = c, .wake = now + (delay.us > 0 ? delay.us : 0)};
    getcontext(&co->ctx);
    co->ctx.uc_stack.ss_sp = malloc(STACK);
    co->ctx.uc_stack.ss_size = STACK;
    co->ctx.uc_link = &sched;
    makecontext(&co->ctx, tramp, 0);
    return co;
}

static void yield_until(int64_t t)
{
    curco->wake = t;
    swapcontext(&curco->ctx, &sched);
}

int32_t k_usleep(int32_t us) { yield_until(tick_up(us)); return 0; }
int32_t k_msleep(int32_t ms) { return k_usleep(ms * 1000); }
int32_t k_sleep(k_timeout_t t) { yield_until(t.us < 0 ? INT64_MAX : tick_up(t.us)); return 0; }
void k_yield(void) { yield_until(now); }
uint64_t k_cycle_get_64(void) { return (uint64_t)now * 168u; }
uint32_t k_cycle_get_32(void) { return (uint32_t)k_cycle_get_64(); }
int64_t k_uptime_get(void) { return now / 1000; }
uint32_t k_uptime_get_32(void) { return (uint32_t)(now / 1000); }

void k_msgq_init(struct k_msgq *q, char *buf, size_t size, uint32_t max)
{
    *q = (struct k_msgq){buf, size, max, 0, 0};
}

int k_msgq_put(struct k_msgq *q, const void *data, k_timeout_t t)
{
    (void)t;
    if (q->used == q->max) {
        return -ENOMSG;
    }
    memcpy(q->buf + ((q->head + q->used) % q->max) * q->size, data, q->size);
    q->used++;
    for (int i = 0; i < cur->nco; i++) {
        if (cur->co[i].waitq == q && cur->co[i].wake > now) {
            cur->co[i].wake = now;
        }
    }
    return 0;
}

int k_msgq_get(struct k_msgq *q, void *data, k_timeout_t t)
{
    if (q->used == 0u && t.us != 0) {
        curco->waitq = q;
        yield_until(t.us < 0 ? INT64_MAX : tick_up(t.us));
        curco->waitq = NULL;
    }
    if (q->used == 0u) {
        return -EAGAIN;
    }
    memcpy(data, q->buf + q->head * q->size, q->size);
    q->head = (q->head + 1u) % q->max;
    q->used--;
    return 0;
}

void k_timer_init(struct k_timer *t, void (*e)(struct k_timer *), void (*s)(struct k_timer *))
{
    *t = (struct k_timer){e, s, NULL};
}

void k_timer_start(struct k_timer *t, k_timeout_t d, k_timeout_t p)
{
    struct tmr *m = NULL;

    for (int i = 0; i < cur->ntm; i++) {
        if (cur->tm[i].t == t) {
            m = &cur->tm[i];
        }
    }
    if (m == NULL) {
        m = &cur->tm[cur->ntm++];
    }
    *m = (struct tmr){t, tick_up(d.us), p.us};
}

void k_work_init(struct k_work *w, void (*fn)(struct k_work *)) { *w = (struct k_work){fn, false}; }

int k_work_submit(struct k_work *w)
{
    if (!w->queued) {
        w->queued = true;
        cur->wq[cur->nwq++] = w;
    }
    return 0;
}

void hs_printk(const char *fmt, ...)
{
    va_list a;

    va_start(a, fmt);
    vfprintf(cur->log, fmt, a);
    va_end(a);
}

int uart_irq_callback_user_data_set(const struct device *d, uart_irq_callback_user_data_t cb, void *u)
{
    cur->port[d->link].cb = cb;
    cur->port[d->link].user = u;
    return 0;
}
void uart_irq_rx_enable(const struct device *d) { cur->port[d->link].en = true; }
int uart_irq_update(const struct device *d) { (void)d; return 1; }
int uart_irq_rx_ready(const struct device *d) { return cur->port[d->link].tail != cur->port[d->link].vis; }
int uart_fifo_read(const struct device *d, uint8_t *buf, int n)
{
    struct port *p = &cur->port[d->link];
    int got = 0;

    while (got < n && p->tail != p->vis) {
        buf[got++] = p->fifo[p->tail];
        p->tail = (p->tail + 1u) % FIFO;
    }
    return got;
}

void uart_poll_out(const struct device *d, unsigned char c)
{
    int hub = cur->port[d->link].hub;

    if (d->link == 2) {
        fputc(c, cur->log);
        return;
    }
    for (int i = 0; hub > 0 && i < nn; i++) {
        for (int l = 1; l < PORTS; l++) {
            struct port *p = &nodes[i].port[l];

            if (&nodes[i] != cur && p->hub == hub) {
                p->fifo[p->head] = c;
                p->at[p->head] = now + QUANTUM_US;
                p->head = (p->head + 1u) % FIFO;
            }
        }
    }
}

static void run_co(struct co *c)
{
    curco = c;
    swapcontext(&sched, &c->ctx);
}

static bool step_node(struct node *n)
{
    bool any = false;

    cur = n;
    *(volatile uint32_t *)0x080FC000ul = n->role;
    for (int l = 1; l < PORTS; l++) {
        struct port *p = &n->port[l];
        bool got = false;

        while (p->vis != p->head && p->at[p->vis] <= now) {
            p->vis = (p->vis + 1u) % FIFO;
            got = true;
        }
        if (got && p->en) {
            p->cb(l == 1 ? &hs_dev_usart1 : l == 3 ? &hs_dev_usart3 : l == 4 ? &hs_dev_uart4 : l == 5 ? &hs_dev_uart5 : &hs_dev_usart6,
                  p->user);
            any = true;
        }
    }
    for (int i = 0; i < n->ntm; i++) {
        if (n->tm[i].next <= now) {
            n->tm[i].next = n->tm[i].period > 0 ? n->tm[i].next + n->tm[i].period : INT64_MAX;
            n->tm[i].t->expiry(n->tm[i].t);
            any = true;
        }
    }
    for (int i = 0; i < n->nwq; i++) { /* the system work queue is cooperative: before threads */
        n->wq[i]->queued = false;
        n->wq[i]->fn(n->wq[i]);
        any = true;
    }
    n->nwq = 0;
    for (int i = n->nco - 1; i >= 0; i--) { /* the worker is created after the logger */
        if (!n->co[i].done && n->co[i].wake <= now) {
            run_co(&n->co[i]);
            any = true;
        }
    }
    return any;
}

static void step(struct node *n)
{
    for (int k = 0; k < 50 && step_node(n); k++) {
    }
}

static struct node *find(const char *name)
{
    for (int i = 0; i < nn; i++) {
        if (strcmp(nodes[i].name, name) == 0) {
            return &nodes[i];
        }
    }
    fprintf(stderr, "hostsim: no node %s\n", name);
    exit(3);
}

/* A node reads its flash words while it boots; nobody else runs in between. */
static void boot(struct node *n, uint32_t idx, uint32_t (*words)[3], int nw)
{
    int (*entry)(void) = (int (*)(void))dlsym(n->so, "main");

    memset((void *)FLASH, 0xFF, FLASH_LEN);
    for (int k = 0; k < nw; k++) {
        if (words[k][0] == idx) {
            *(uint32_t *)(uintptr_t)words[k][1] = words[k][2];
        }
    }
    cur = n;
    n->up = true;
    for (int l = 1; l < PORTS; l++) { /* bytes sent before the board was up are lost */
        n->port[l].tail = n->port[l].vis = n->port[l].head;
    }
    *(volatile uint32_t *)0x080FC000ul = n->role;
    (void)entry();
    step(n);
    memset((void *)FLASH, 0xFF, FLASH_LEN);
}

int main(int argc, char **argv)
{
    FILE *f = argc == 2 ? fopen(argv[1], "r") : NULL;
    char line[1024];
    int64_t end = 0;
    int hubs = 0;
    uint32_t words[512][3];
    int nw = 0;

    if (f == NULL) {
        fprintf(stderr, "usage: hostsim CONFIG\n");
        return 3;
    }
    if (mmap((void *)FLASH, FLASH_LEN, PROT_READ | PROT_WRITE,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) != (void *)FLASH) {
        perror("hostsim: flash window");
        return 3;
    }
    while (fgets(line, sizeof(line), f) != NULL) {
        char a[256], b[512], c[512];
        unsigned long x, y;

        if (sscanf(line, "node %255s %511s %lu %511s", a, b, &x, c) == 4) {
            struct node *n = &nodes[nn++];

            snprintf(n->name, sizeof(n->name), "%.7s", a);
            n->so = dlopen(b, RTLD_NOW | RTLD_LOCAL);
            if (n->so == NULL) {
                fprintf(stderr, "hostsim: %s\n", dlerror());
                return 3;
            }
            n->role = (uint32_t)x;
            n->log = fopen(c, "w");
            n->halt = INT64_MAX;
        } else if (sscanf(line, "word %255s %lx %lu", a, &x, &y) == 3 && nw < 512) {
            words[nw][0] = (uint32_t)(find(a) - nodes);
            words[nw][1] = (uint32_t)x;
            words[nw++][2] = (uint32_t)y;
        } else if (strncmp(line, "hub ", 4) == 0) {
            hubs++;
            for (char *t = strtok(line + 4, " \n"); t != NULL; t = strtok(NULL, " \n")) {
                char *dot = strchr(t, '.');

                *dot = '\0';
                find(t)->port[atoi(dot + 1)].hub = hubs;
            }
        } else if (sscanf(line, "halt %255s %lu", a, &x) == 2) {
            find(a)->halt = (int64_t)x;
        } else if (sscanf(line, "boot %255s %lu", a, &x) == 2) {
            find(a)->boot = (int64_t)x;
        } else if (sscanf(line, "run %lu", &x) == 1) {
            end = (int64_t)x;
        }
    }
    fclose(f);
    for (now = 0; now <= end; now += QUANTUM_US) {
        for (int i = 0; i < nn; i++) {
            if (!nodes[i].up && now >= nodes[i].boot) {
                boot(&nodes[i], (uint32_t)i, words, nw);
            }
            if (nodes[i].up && now < nodes[i].halt) {
                step(&nodes[i]);
            }
        }
    }
    for (int i = 0; i < nn; i++) {
        fclose(nodes[i].log);
    }
    return 0;
}
