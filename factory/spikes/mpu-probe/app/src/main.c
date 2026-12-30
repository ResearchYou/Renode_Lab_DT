/* MPU/userspace probe (mu01, rewritten by mu02). One application; the bench's MODE
 * register picks the case. Base config prj.conf is stackwatch-probe's (mode 31 is the
 * calibration). user.conf adds CONFIG_USERSPACE=y (modes 1, 2, 400); q5.conf is without
 * userspace and programs the MPU by hand (modes 600..603).
 * Every graded-looking case writes one "CASE" line to the bench:
 *   id faulted reason mmfar target before after done seen plugin_named
 */
#include <stdbool.h>
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/fatal.h>
#include <zephyr/app_memory/mem_domain.h>
#include <zephyr/sys/libc-hooks.h>
#include <zephyr/sys/printk.h>
#include <cmsis_core.h>

#define BENCH 0x50000000u
#define REG(o) (*(volatile uint32_t *)(BENCH + (o)))
#define MODE REG(0x1004)
#define PUMP REG(0x100C)
#define GEN_REG REG(0x1024)
#define DONE_REG REG(0x1028)
#define MARK(tag, v) (REG(0x1100 + 4 * (tag)) = (uint32_t)(v))

#define ADDR(p) ((uint32_t)(uintptr_t)(p))
#define WORD(a) (*(volatile uint32_t *)(uintptr_t)(a))

/* mempool is supervisor memory; a user partition is its first N bytes. */
#define STACK_OFF 8192u
#define FAR_OFF 12288u
static uint8_t mempool[16384] __aligned(1024);
#define FAR (ADDR(mempool) + FAR_OFF)

#define RC(x) do { int rc_ = (x); if (rc_ != 0 || verbose) \
    printk("RC line=%d %s = %d\n", __LINE__, #x, rc_); } while (0)

static struct k_thread plugin_thread;
static bool verbose;

static volatile uint32_t fault_count, f_reason, f_mmfar, f_plugin;

/* ---- calibration mode 31: stackwatch-probe guard_31 ---- */
static K_THREAD_STACK_ARRAY_DEFINE(cal_stacks, 3, 1024);
static struct k_thread cal_threads[3];

static __noinline int deep_sleeping(int n)
{
    volatile uint32_t buf[16];
    for (int i = 15; i >= 0; i--) buf[i] = n;
    k_msleep(1);
    return n > 40 ? 0 : deep_sleeping(n + 1) + buf[0];
}

static void cal_entry(void *a, void *b, void *c)
{
    uint32_t m = MODE;
    if ((int)a == (int)(m % 10) - 1) {
        k_msleep(5);
        deep_sleeping(0);
        MARK(20, 0);
    }
    k_sleep(K_FOREVER);
}

static void cal_start(void)
{
    for (int i = 0; i < 3; i++) {
        k_thread_create(&cal_threads[i], cal_stacks[i], 1024,
                        cal_entry, (void *)(intptr_t)i, NULL, NULL, 5, 0, K_NO_WAIT);
    }
    k_sleep(K_FOREVER);
}

/* ---- fatal handler ---- */
static void dump_mpu(void)
{
    uint32_t rnr = MPU->RNR;
    printk("MPU TYPE=%08x CTRL=%08x CONTROL=%08x mempool=%08x\n",
           MPU->TYPE, MPU->CTRL, __get_CONTROL(), ADDR(mempool));
    for (uint32_t i = 0; i < 8; i++) {
        MPU->RNR = i;
        printk("MPU R%u RBAR=%08x RASR=%08x\n", i, MPU->RBAR, MPU->RASR);
    }
    MPU->RNR = rnr;
}

void k_sys_fatal_error_handler(unsigned int reason, const struct arch_esf *esf)
{
    uint32_t mode = MODE;
    const char *name = k_thread_name_get(k_current_get());

    fault_count++;
    f_reason = reason;
    f_mmfar = SCB->MMFAR;
    f_plugin = (k_current_get() == &plugin_thread) && name && strcmp(name, "plugin") == 0;

    if (mode == 31) {
        MARK(1, reason);
        printk("CAL FAULT reason=%08x\n", reason);
        for (;;) { }
    }
    if (fault_count == 1) dump_mpu();
    printk("FAULT n=%u reason=%08x mmfar=%08x pc=%08x thread=%s\n", fault_count,
           reason, f_mmfar, esf ? esf->basic.pc : 0, name ? name : "?");
#if !defined(CONFIG_USERSPACE)
    /* without userspace nPRIV is global: give it back before another thread runs */
    __set_CONTROL(__get_CONTROL() & ~1u);
#endif
    /* return: Zephyr aborts the faulting thread */
}

/* ---- the case table ---- */
enum kind { K_WRITE, K_READ, K_STACK };
struct tcase {
    uint32_t id, kind, psize, allowed, pre, target;
};
/* pre: 0 none; 1 a supervisor thread wrote the forbidden word; 2 an ISR wrote it */
#define SUP_BEFORE 0x5A5A5A5Au
#define SUP_PRE 0x77777777u
#define BAD 0xDEADBEEFu

#define FLAG(n) (ADDR(mempool) + (n) - 8u)
#define DONE(n) (ADDR(mempool) + (n) - 4u)
#define SEEN(n) (ADDR(mempool) + (n) - 12u)

/* the untrusted code: allowed writes, optionally wait for the supervisor, one forbidden access */
static inline void plugin_body(uint32_t base, uint32_t n, uint32_t allowed, uint32_t pre,
                               uint32_t kind, uint32_t target, uint32_t id)
{
    volatile uint32_t *w = (volatile uint32_t *)(uintptr_t)base;
    uint32_t words = (n - 12u) / 4u;

    for (uint32_t i = 0; i < allowed; i++) w[i % words] = 0x11110000u + i;
    if (pre) {
        while (WORD(base + n - 8u) == 0u) { }
    }
    if (kind == K_READ) {
        WORD(base + n - 12u) = WORD(target);
    } else {
        WORD(target) = BAD;
    }
    WORD(base + n - 4u) = 0xD00D0000u | id;
}

static void report(const struct tcase *c, uint32_t before, uint32_t after,
                   uint32_t done, uint32_t seen)
{
    uint32_t f[10] = {c->id, fault_count, fault_count ? f_reason : 0,
                      fault_count ? f_mmfar : 0, c->target, before, after, done, seen,
                      fault_count ? f_plugin : 0};
    for (int i = 0; i < 10; i++) REG(0x1040 + 4 * i) = f[i];
    REG(0x1070) = 1;
    printk("CASE %u kind=%u N=%u allowed=%u pre=%u target=%08x faulted=%u reason=%x mmfar=%08x "
           "before=%08x after=%08x done=%08x seen=%08x named=%u\n", c->id, c->kind, c->psize,
           c->allowed, c->pre, c->target, f[1], f[2], f[3], before, after, done, seen, f[9]);
}

static struct tcase table_case(uint32_t i)
{
    static const uint32_t ns[3] = {32, 256, 1024}, ds[5] = {0, 32, 64, 256, 1024};
    struct tcase c = {.id = 100 + i, .kind = K_WRITE};
    c.psize = ns[i / 30];
    c.allowed = ((i / 15) % 2) ? 1000 : 1;
    c.pre = (i / 5) % 3;
    c.target = ADDR(mempool) + c.psize + ds[i % 5];
    return c;
}
#define TABLE_N 90u

#if defined(CONFIG_USERSPACE)
static K_THREAD_STACK_DEFINE(plugin_stack_obj, 1024);
static struct k_mem_partition parts[3] = {
    {.start = (uintptr_t)mempool, .size = 32, .attr = K_MEM_PARTITION_P_RW_U_RW},
    {.start = (uintptr_t)mempool, .size = 256, .attr = K_MEM_PARTITION_P_RW_U_RW},
    {.start = (uintptr_t)mempool, .size = 1024, .attr = K_MEM_PARTITION_P_RW_U_RW},
};
static struct k_mem_domain doms[3];
#define DOM(n) (&doms[(n) == 32 ? 0 : (n) == 256 ? 1 : 2])

static void domains_init(void)
{
    for (int i = 0; i < 3; i++) {
        /* z_libc_partition holds z_arm_tls_ptr, which z_thread_entry reads in user mode */
        struct k_mem_partition *p[2] = {&z_libc_partition, &parts[i]};
        RC(k_mem_domain_init(&doms[i], 2, p));
    }
}

static void plugin_create(k_thread_entry_t entry, void *a, void *b, void *c, uint32_t n)
{
    k_thread_create(&plugin_thread, plugin_stack_obj, K_THREAD_STACK_SIZEOF(plugin_stack_obj),
                    entry, a, b, c, 5, K_USER, K_FOREVER);
    k_thread_name_set(&plugin_thread, "plugin");
    RC(k_mem_domain_add_thread(DOM(n), &plugin_thread));
}

/* ---- Q1 ---- */
static K_SEM_DEFINE(q1_sem, 0, 1);

static void plugin_q1_entry(void *a, void *b, void *c)
{
    volatile uint32_t *p = (volatile uint32_t *)a;
    p[0] = 0x600D0000u;                 /* allowed write before any system call */
    int32_t left = k_sleep(K_MSEC(5));
    p[1] = 0x6001u + (uint32_t)left;
    k_sem_give(&q1_sem);
    p[2] = 0x6002u;                     /* allowed write after the system calls */
}

static void run_q1(void)
{
    volatile uint32_t *p = (volatile uint32_t *)mempool;
    p[0] = p[1] = p[2] = 0;
    verbose = true;
    domains_init();
    plugin_create(plugin_q1_entry, mempool, NULL, NULL, 32);
    k_thread_access_grant(&plugin_thread, &q1_sem);
    k_thread_start(&plugin_thread);
    int take = k_sem_take(&q1_sem, K_MSEC(200));
    int join = k_thread_join(&plugin_thread, K_MSEC(200));
    MARK(30, take);
    MARK(31, p[0]);
    MARK(32, p[1]);
    MARK(33, p[2]);
    MARK(34, join);
    MARK(35, fault_count);
    printk("Q1 take=%d join=%d w0=%08x w1=%08x w2=%08x faults=%u\n",
           take, join, p[0], p[1], p[2], fault_count);
    dump_mpu();
}

/* ---- Q2 and Q3 ---- */
static void plugin_case_entry(void *a, void *b, void *c)
{
    uint32_t target = ADDR(a), n = ADDR(b), x = ADDR(c);
    plugin_body(ADDR(mempool), n, (x >> 8) & 0xffffu, (x >> 4) & 0xfu, x & 0xfu, target, x >> 24);
}

static void pre_isr(struct k_timer *t)
{
    const struct tcase *c = k_timer_user_data_get(t);
    WORD(c->target) = SUP_PRE;
    WORD(FLAG(c->psize)) = 1;
}
static K_TIMER_DEFINE(pre_timer, pre_isr, NULL);

static void run_case(struct tcase c)
{
    uint32_t short_id = c.id & 0xffu;
    fault_count = 0;
    WORD(FLAG(c.psize)) = 0;
    WORD(DONE(c.psize)) = 0;
    WORD(SEEN(c.psize)) = 0;
    uint32_t x = (short_id << 24) | (c.allowed << 8) | (c.pre << 4) | c.kind;
    plugin_create(plugin_case_entry, (void *)(uintptr_t)c.target, (void *)(uintptr_t)c.psize,
                  (void *)(uintptr_t)x, c.psize);
    if (c.kind == K_STACK) {
        c.target = plugin_thread.stack_info.start - 4u;
        /* recreate with the real address */
        k_thread_abort(&plugin_thread);
        plugin_create(plugin_case_entry, (void *)(uintptr_t)c.target,
                      (void *)(uintptr_t)c.psize, (void *)(uintptr_t)x, c.psize);
    }
    bool sram = c.target >= ADDR(mempool) && c.target < ADDR(mempool) + sizeof(mempool);
    if (sram) WORD(c.target) = SUP_BEFORE;
    uint32_t before = WORD(c.target);
    k_thread_start(&plugin_thread);
    if (c.pre == 1) {                   /* this supervisor thread preempts and writes */
        k_sleep(K_MSEC(1));
        WORD(c.target) = SUP_PRE;
        WORD(FLAG(c.psize)) = 1;
    } else if (c.pre == 2) {            /* an ISR writes while the plugin stays current */
        k_timer_user_data_set(&pre_timer, &c);
        k_timer_start(&pre_timer, K_MSEC(1), K_NO_WAIT);
    }
    if (k_thread_join(&plugin_thread, K_MSEC(20)) != 0) {
        printk("CASE %u did not end\n", c.id);
        k_thread_abort(&plugin_thread);
    }
    k_timer_stop(&pre_timer);
    report(&c, before, WORD(c.target), WORD(DONE(c.psize)), WORD(SEEN(c.psize)));
}

static void run_tables(void)
{
    domains_init();
    /* Q2: id 1..5 = (a)..(e); (f) twice: 6 = 4 bytes under stack_info.start, which is
     * still inside the thread's own stack region; 7 = 4 bytes under the stack object */
    struct tcase q2[7] = {
        {1, K_WRITE, 32, 1, 0, FAR},
        {2, K_READ, 32, 1, 0, FAR},
        {3, K_WRITE, 256, 1, 0, ADDR(mempool) + 256},
        {4, K_WRITE, 32, 1, 0, 0x40020C14u},
        {5, K_WRITE, 32, 1, 0, 0x080E0000u},
        {6, K_STACK, 32, 1, 0, 0},
        {7, K_WRITE, 32, 1, 0, ADDR(plugin_stack_obj) - 4u},
    };
    /* K_STACK needs a placeholder target that is not 0 for the first create */
    q2[5].target = FAR;
    for (int i = 0; i < 7; i++) run_case(q2[i]);
    printk("STACK object=%08x info.start=%08x\n", ADDR(plugin_stack_obj),
           ADDR(plugin_thread.stack_info.start));
    for (uint32_t i = 0; i < TABLE_N; i++) run_case(table_case(i));
    DONE_REG = 7 + TABLE_N;
}

/* ---- Q4 / Q6 ---- */
static struct k_thread pulse_thread;
static K_THREAD_STACK_DEFINE(pulse_stack, 1024);

static void plugin_q4_entry(void *a, void *b, void *c)
{
    WORD(a) = 0xD00D0000u | ADDR(b);    /* allowed */
    WORD(c) = 0xBAD00000u | ADDR(b);    /* forbidden */
    WORD(a) = 0;                        /* not reached */
}

static void pulse_entry(void *a, void *b, void *c)
{
    for (;;) {
        PUMP = 1;
        k_sleep(K_MSEC(10));
    }
}

static void run_q4(void)
{
    uint32_t caught = 0, ran = 0;
    domains_init();
    k_thread_create(&pulse_thread, pulse_stack, K_THREAD_STACK_SIZEOF(pulse_stack),
                    pulse_entry, NULL, NULL, NULL, -1, 0, K_NO_WAIT);
    for (uint32_t gen = 1; gen <= 100; gen++) {
        GEN_REG = gen;
        WORD(mempool) = 0;
        WORD(FAR) = 0x11111111u;
        fault_count = 0;
        plugin_create(plugin_q4_entry, mempool, (void *)(uintptr_t)gen,
                      (void *)(uintptr_t)FAR, 32);
        k_thread_start(&plugin_thread);
        k_thread_join(&plugin_thread, K_MSEC(20));
        ran += WORD(mempool) == (0xD00D0000u | gen);
        caught += fault_count == 1 && f_plugin && f_mmfar == FAR && WORD(FAR) == 0x11111111u;
        if (gen == 100) {
            MARK(31, WORD(mempool));
            MARK(32, WORD(FAR));
        }
        k_sleep(K_MSEC(98));
    }
    MARK(33, ran);
    MARK(34, caught);
    DONE_REG = caught;
    printk("Q4 ran=%u caught=%u\n", ran, caught);
}
#endif /* CONFIG_USERSPACE */

/* ---- Q5: the MPU by hand, CONFIG_USERSPACE=n ---- */
#if !defined(CONFIG_USERSPACE)
/* variant: 0 right; 1 SRAM region numbered above the user's; 2 data base not aligned
 * to the region size; 3 no DSB/ISB after CTRL */
static uint32_t variant;

static void mpu_region(uint32_t rnr, uint32_t base, uint32_t lg, uint32_t ap, bool xn)
{
    MPU->RNR = rnr;
    MPU->RBAR = base;
    MPU->RASR = 1u | ((lg - 1u) << 1) | (ap << 24) | (xn ? (1u << 28) : 0u);
}

static void mpu_setup(uint32_t data_base, uint32_t data_lg)
{
    __DSB();
    MPU->CTRL = 0;
    __DSB();
    __ISB();
    for (uint32_t i = 0; i < 8; i++) {
        MPU->RNR = i;
        MPU->RASR = 0;
    }
    uint32_t sram = (variant == 1) ? 6 : 1;
    mpu_region(0, 0x08000000u, 20, 6, false);              /* flash: read, execute */
    mpu_region(sram, 0x20000000u, 17, 1, true);            /* all SRAM: privileged */
    mpu_region(2, 0x50000000u, 13, 1, true);               /* bench: privileged */
    mpu_region(3, 0x40000000u, 20, 1, true);               /* peripherals: privileged */
    mpu_region(4, ADDR(mempool) + STACK_OFF, 10, 3, true); /* plugin stack */
    mpu_region(5, data_base, data_lg, 3, true);            /* plugin data */
    MPU->CTRL = 1u | (1u << 2);                            /* ENABLE | PRIVDEFENA */
    if (variant != 3) {
        __DSB();
        __ISB();
    }
}

static void plugin_case_entry(void *a, void *b, void *c)
{
    const struct tcase *t = a;
    /* read everything from supervisor memory before dropping privilege */
    uint32_t n = t->psize, allowed = t->allowed, pre = t->pre, kind = t->kind;
    uint32_t target = t->target, id = t->id & 0xffu, base = ADDR(b), v = variant;

    __set_CONTROL(__get_CONTROL() | 1u);
    if (v != 3) __ISB();
    plugin_body(base, n, allowed, pre, kind, target, id);
    for (;;) { }
}

static K_SEM_DEFINE(end_sem, 0, 1);
static void end_isr(struct k_timer *t)
{
    __set_CONTROL(__get_CONTROL() & ~1u);
    k_sem_give(&end_sem);
}
static void pre_isr(struct k_timer *t)
{
    const struct tcase *c = k_timer_user_data_get(t);
    uint32_t base = ADDR(mempool) + ((variant == 2) ? 512u : 0u);
    WORD(c->target) = SUP_PRE;
    WORD(base + c->psize - 8u) = 1;
}
static K_TIMER_DEFINE(end_timer, end_isr, NULL);
static K_TIMER_DEFINE(pre_timer, pre_isr, NULL);

static void run_case(struct tcase c)
{
    uint32_t base = ADDR(mempool) + ((variant == 2) ? 512u : 0u);
    uint32_t lg = (c.psize == 32) ? 5 : (c.psize == 256) ? 8 : 10;

    fault_count = 0;
    WORD(base + c.psize - 8u) = 0;
    WORD(base + c.psize - 4u) = 0;
    WORD(base + c.psize - 12u) = 0;
    WORD(c.target) = SUP_BEFORE;
    uint32_t before = WORD(c.target);
    k_thread_create(&plugin_thread, (k_thread_stack_t *)(mempool + STACK_OFF), 1024,
                    plugin_case_entry, &c, (void *)(uintptr_t)base, NULL, 5, 0, K_FOREVER);
    k_thread_name_set(&plugin_thread, "plugin");
    mpu_setup(base, lg);
    if (c.pre == 1) {                   /* a supervisor thread writes, then the plugin runs */
        WORD(c.target) = SUP_PRE;
        WORD(base + c.psize - 8u) = 1;
    } else if (c.pre == 2) {            /* an ISR writes while the plugin stays current */
        k_timer_user_data_set(&pre_timer, &c);
        k_timer_start(&pre_timer, K_MSEC(1), K_NO_WAIT);
    }
    k_sem_reset(&end_sem);
    k_timer_start(&end_timer, K_MSEC(5), K_NO_WAIT);
    k_thread_start(&plugin_thread);
    k_sem_take(&end_sem, K_FOREVER);
    k_timer_stop(&pre_timer);
    k_thread_abort(&plugin_thread);
    report(&c, before, WORD(c.target), WORD(base + c.psize - 4u), WORD(base + c.psize - 12u));
}

static void run_q5(uint32_t mode)
{
    variant = mode - 600u;
    if (variant == 0) {
        struct tcase q2[3] = {
            {1, K_WRITE, 32, 1, 0, FAR},
            {2, K_READ, 32, 1, 0, FAR},
            {3, K_WRITE, 256, 1, 0, ADDR(mempool) + 256},
        };
        for (int i = 0; i < 3; i++) run_case(q2[i]);
        for (uint32_t i = 0; i < TABLE_N; i++) run_case(table_case(i));
    } else {
        /* wrong versions, N=1024: a far forbidden word, and the word 256 past the end of
         * the partition the student meant (variant 2 meant mempool+512..+1536) */
        uint32_t end = ADDR(mempool) + ((variant == 2) ? 512u : 0u) + 1024u;
        struct tcase w[2] = {
            {10 * variant + 1, K_WRITE, 1024, 1, 0, FAR},
            {10 * variant + 2, K_WRITE, 1024, 1, 0, end + 256u},
        };
        for (int i = 0; i < 2; i++) run_case(w[i]);
        if (variant == 2) {
            /* what the region does cover: a word below the partition the student meant */
            struct tcase low = {23, K_WRITE, 1024, 1, 0, ADDR(mempool) + 64u};
            run_case(low);
        }
    }
    DONE_REG = variant;
}
#endif /* !CONFIG_USERSPACE */

int main(void)
{
    uint32_t mode = MODE;
    printk("MU02 BOOT mode=%u mempool=%08x\n", mode, ADDR(mempool));
    PUMP = 1;
    k_sleep(K_MSEC(1));
    if (mode == 31) {
        cal_start();
    }
#if defined(CONFIG_USERSPACE)
    else if (mode == 1) {
        run_q1();
    } else if (mode == 2) {
        run_tables();
    } else if (mode == 400) {
        run_q4();
    }
#else
    else if (mode >= 600 && mode <= 603) {
        run_q5(mode);
    }
#endif
    k_sleep(K_FOREVER);
    return 0;
}
