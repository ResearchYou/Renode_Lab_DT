/* sw01 probe: one build, the bench's MODE register picks what happens. */
#include <zephyr/kernel.h>
#include <zephyr/irq.h>
#include <zephyr/fatal.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/reboot.h>
#include <zephyr/sys/crc.h>

#define BENCH 0x50000000u
#define STORE ((volatile uint32_t *)BENCH)
#define REG(o) (*(volatile uint32_t *)(BENCH + (o)))
#define PTR REG(0x1000)
#define MODE REG(0x1004)
#define BOOT REG(0x1008)
#define PUMP REG(0x100C)
#define MARK(tag, v) (REG(0x1100 + 4 * (tag)) = (uint32_t)(v))
#define MAGIC 0x53574154u
#define SLOTS 4
#define WORDS 8

extern void udf_site(void);
static volatile int again;

static uint32_t newest(int *slot)
{
    uint32_t best = 0;
    *slot = -1;
    for (int s = 0; s < SLOTS; s++) {
        uint32_t w[WORDS];
        for (int i = 0; i < WORDS; i++) w[i] = STORE[s * WORDS + i];
        if (w[0] == MAGIC && w[7] == crc32_ieee((uint8_t *)w, 28) && w[1] >= best) {
            best = w[1];
            *slot = s;
        }
    }
    return best;
}

static K_THREAD_STACK_ARRAY_DEFINE(stacks, 3, 1024);
static struct k_thread threads[3];

static uint32_t thread_no(void)
{
    for (int i = 0; i < 3; i++) if (k_current_get() == &threads[i]) return i + 1;
    return 0;
}

#define STORE_BUSY REG(0x1010)
static void put_wait(int idx, uint32_t v)
{
    while (STORE_BUSY) { }
    STORE[idx] = v;
}

void k_sys_fatal_error_handler(unsigned int reason, const struct arch_esf *esf)
{
    uint32_t mmfar = SCB->MMFAR, cfsr = SCB->CFSR;

    MARK(9, 0);
    PUMP = 0;
    MARK(9, 1);
    MARK(1, reason);
    MARK(2, esf->basic.pc);
    MARK(3, esf->basic.lr);
    MARK(4, esf->basic.xpsr);
    MARK(5, k_is_in_isr());
    MARK(14, __get_IPSR());
    MARK(6, thread_no());
    MARK(13, k_current_get()->stack_info.start);
    MARK(7, mmfar);
    MARK(8, cfsr);
    int slot;
    uint32_t w[WORDS] = { MAGIC, 0, reason, esf->basic.pc, esf->basic.lr,
                          esf->basic.xpsr & 0x1ff, thread_no(), 0 };
    w[1] = newest(&slot) + 1;
    w[7] = crc32_ieee((uint8_t *)w, 28);
    MARK(10, 0);
    slot = (slot + 1) % SLOTS;
    if (MODE == 14) {
        for (int i = 0; i < WORDS; i++) put_wait(slot * WORDS + i, w[i]);
        while (STORE_BUSY) { }
        MARK(10, 1);
        STORE[slot * WORDS + 8] = 1;   /* accepted: idle */
        STORE[slot * WORDS + 9] = 2;   /* written while busy: must be refused */
    } else {
        for (int i = 0; i < WORDS; i++) STORE[slot * WORDS + i] = w[i];
    }
    MARK(10, 1);
    if (MODE == 6 && !again) {
        again = 1;
        MARK(15, 6);
        k_panic();
        MARK(15, 7);
    }
    if (MODE == 5 && !again) {
        again = 1;
        MARK(15, 1);
        udf_site();
        MARK(15, 2);
    }
    irq_lock();
    for (;;) __WFI();
}

static __noinline void do_panic(void) { k_panic(); }
static __noinline void do_oops(void) { k_oops(); }

static void isr(const void *arg)
{
    void (*volatile fn)(void) = (void (*)(void))(uintptr_t)PTR;
    fn();
}

static __noinline int deep(int n)
{
#ifdef SPARSE
    volatile uint32_t buf[16];
    buf[0] = n;
#else
    /* every word of the frame is written, top down, so no frame steps over the guard */
    volatile uint32_t buf[16];
    for (int i = 15; i >= 0; i--) buf[i] = n;
#endif
    return n > 100000 ? 0 : deep(n + 1) + buf[0];
}

static __noinline int deep_sleeping(int n)
{
    volatile uint32_t buf[16];
    for (int i = 15; i >= 0; i--) buf[i] = n;
    k_msleep(1);
    return n > 40 ? 0 : deep_sleeping(n + 1) + buf[0];
}

/* MODE 21..23: one store below thread (MODE-21)'s own stack; 31..33: recursion that sleeps */
static void entry2(void *a, void *b, void *c)
{
    uint32_t m = MODE;
    if ((int)a == (int)(m % 10) - 1) {
        k_msleep(5);
        if (m < 30) {
            MARK(19, k_current_get()->stack_info.start);
            *(volatile uint32_t *)(k_current_get()->stack_info.start - 16) = 0x1234;
            MARK(20, *(volatile uint32_t *)(k_current_get()->stack_info.start - 16));
        } else {
            deep_sleeping(0);
            MARK(20, 0);
        }
    }
    k_sleep(K_FOREVER);
}

static void sup_expired(struct k_timer *t)
{
    MARK(16, k_current_get() == &threads[0]);
    MARK(17, k_is_in_isr());
}
static K_TIMER_DEFINE(sup, sup_expired, NULL);

static void stuck(void *a, void *b, void *c)
{
    MARK(18, 1);
    for (;;) { }
}

static void entry(void *a, void *b, void *c)
{
    if ((int)a == (int)(MODE - 11)) {
        k_msleep(5);
        deep(0);
    }
    k_sleep(K_FOREVER);
}

int main(void)
{
    uint32_t mode = MODE, boot = BOOT;
    int slot;
    uint32_t seq = newest(&slot);

    MARK(12, boot);
    MARK(11, seq);
    printk("BOOT %u mode=%u newest=%u udf=%p panic=%p oops=%p\n", boot, mode, seq,
           (void *)udf_site, (void *)do_panic, (void *)do_oops);
    PUMP = 1;
    if (boot > 0 && mode != 10 && mode != 16) {
        return 0;
    }
    IRQ_CONNECT(62, 2, isr, NULL, 0);
    irq_enable(62);
    k_msleep(10);
    switch (mode) {
    case 1: do_panic(); break;
    case 2: do_oops(); break;
    case 3: break; /* the bench raises the line */
    case 4: case 5: case 6: case 7: case 10: case 14: case 16: {
        void (*volatile fn)(void) = (void (*)(void))(uintptr_t)PTR;
        fn();
        break;
    }
    case 15:
        k_timer_start(&sup, K_MSEC(20), K_NO_WAIT);
        k_thread_create(&threads[0], stacks[0], 1024, stuck, NULL, NULL, NULL, 5, 0, K_NO_WAIT);
        break;
    case 21: case 22: case 23: case 31: case 32: case 33:
        for (int i = 0; i < 3; i++) {
            k_thread_create(&threads[i], stacks[i], 1024, entry2, (void *)i, NULL, NULL, 5, 0, K_NO_WAIT);
        }
        break;
    case 9: MARK(15, 9); sys_reboot(SYS_REBOOT_COLD); break;
    case 11: case 12: case 13:
        for (int i = 0; i < 3; i++) {
            k_thread_create(&threads[i], stacks[i], 1024, entry, (void *)i, NULL, NULL, 5, 0, K_NO_WAIT);
        }
        break;
    }
    k_sleep(K_FOREVER);
    return 0;
}
