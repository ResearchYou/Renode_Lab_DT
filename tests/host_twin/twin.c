/* Host twin of the AquaLine bench: the participant's PLC sources and the trusted field node,
 * compiled natively, on one simulated RS-485 bus and one virtual clock.
 *
 *     twin PLC.so NODE1.so .. NODE5.so OUT_DIR SECONDS FAULT_MASK PHASE_MS
 *
 * Every machine is a coroutine that runs until it sleeps. Sleeping follows Zephyr's tick rule
 * (2 kHz, ceil(us / tick) + 1 ticks, wake on a tick edge), a byte reaches the other machines
 * BYTE_DELAY_US after it was sent (Renode hands back-to-back bytes over at one instant), and
 * code takes no time except at boot and while it prints: the sleep after a long print starts
 * late enough to fall on another tick, as in Renode. The result is the n0.log .. n5.log of a
 * Renode run, for plc_report.py. It is a prediction: only a Renode run is evidence.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <ucontext.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>

#define MACHINES 6
#define TICK_US 500u
#define BYTE_DELAY_US 4u
#define NODE_LATE_US 1600u
/* What the logs of the recorded Renode runs show (run aql21c): every machine reaches main()
 * about 100 us after its tick 0 (N BOOT t=100), a printed character takes 1 us (27 us between
 * two 27-character HMI lines), each byte of a hex dump 5 us more to format, and a tick comes
 * 10 ppm of the uptime late, falling back every 100 us quantum (N STATE t=201002, 401004). */
#ifndef BOOT_US
#define BOOT_US 100u
#endif
#ifndef CHAR_US
#define CHAR_US 1u
#endif
#ifndef HEX_BYTE_US
#define HEX_BYTE_US 5u
#endif
#ifndef DRIFT_DIVISOR
#define DRIFT_DIVISOR 100000u
#endif
#define QUANTUM_US 100u
#define STACK_BYTES (1024u * 1024u)
#define FIFO_LEN 4096u
#define WIRE_LEN 65536u
#define ROLE_ADDR 0x080FC000u
#define PAGE 4096u

struct machine {
    ucontext_t ctx;
    int (*entry)(void);
    uint64_t wake_us, late_us, run_us; /* run_us: time spent since the last wake */
    uart_irq_callback_user_data_t isr;
    void *user;
    uint8_t fifo[FIFO_LEN];
    unsigned head, used;
    FILE *log;
    int done;
};

struct wire_byte {
    uint64_t at_us;
    uint8_t from, byte;
};

const struct device twin_usart3 = {0};
static struct machine machines[MACHINES];
static struct wire_byte wire[WIRE_LEN];
static unsigned wire_head, wire_used;
static ucontext_t scheduler;
static int current;
static uint64_t clock_us;

uint64_t twin_now_us(void)
{
    return clock_us - machines[current].late_us + machines[current].run_us;
}

void twin_sleep_us(uint64_t us)
{
    struct machine *m = &machines[current];
    uint64_t local = clock_us - m->late_us + m->run_us;
    uint64_t ticks = (us + TICK_US - 1u) / TICK_US + 1u;
    uint64_t edge = (local / TICK_US + ticks) * TICK_US;

    m->wake_us = edge + edge / DRIFT_DIVISOR % QUANTUM_US + m->late_us;
    m->run_us = 0u;
    swapcontext(&m->ctx, &scheduler);
}

void twin_vprintk(const char *fmt, va_list args)
{
    char text[2048];
    const char *hex;
    uint64_t cost;

    vsnprintf(text, sizeof(text), fmt, args);
    fputs(text, machines[current].log);
    cost = strlen(text) * CHAR_US;
    hex = strstr(text, "hex=");
    if (hex != NULL) {
        cost += strcspn(hex + 4, "\n") / 2u * HEX_BYTE_US; /* one snprintf per byte */
    }
    machines[current].run_us += cost;
}

void twin_printk(const char *fmt, ...)
{
    va_list args;

    va_start(args, fmt);
    twin_vprintk(fmt, args);
    va_end(args);
}

int uart_irq_callback_user_data_set(const struct device *dev, uart_irq_callback_user_data_t cb, void *user)
{
    (void)dev;
    machines[current].isr = cb;
    machines[current].user = user;
    return 0;
}

void uart_irq_rx_enable(const struct device *dev)
{
    (void)dev;
}

int uart_irq_update(const struct device *dev)
{
    (void)dev;
    return 1;
}

int uart_irq_rx_ready(const struct device *dev)
{
    (void)dev;
    return machines[current].used > 0u;
}

int uart_fifo_read(const struct device *dev, uint8_t *buf, int len)
{
    struct machine *m = &machines[current];
    int n = 0;

    (void)dev;
    while (n < len && m->used > 0u) {
        buf[n++] = m->fifo[m->head];
        m->head = (m->head + 1u) % FIFO_LEN;
        m->used--;
    }
    return n;
}

void uart_poll_out(const struct device *dev, unsigned char byte)
{
    (void)dev;
    if (wire_used == WIRE_LEN) {
        fprintf(stderr, "twin: wire full\n");
        exit(2);
    }
    wire[(wire_head + wire_used) % WIRE_LEN] =
        (struct wire_byte){clock_us + BYTE_DELAY_US, (uint8_t)current, byte};
    wire_used++;
}

static void deliver(void)
{
    uint64_t at = wire[wire_head].at_us;

    clock_us = at;
    while (wire_used > 0u && wire[wire_head].at_us == at) {
        struct wire_byte b = wire[wire_head];

        wire_head = (wire_head + 1u) % WIRE_LEN;
        wire_used--;
        for (int i = 0; i < MACHINES; i++) {
            struct machine *m = &machines[i];

            if (i == b.from || m->isr == NULL || m->used == FIFO_LEN) {
                continue;
            }
            m->fifo[(m->head + m->used) % FIFO_LEN] = b.byte;
            m->used++;
        }
    }
    for (int i = 0; i < MACHINES; i++) {
        if (machines[i].isr != NULL && machines[i].used > 0u) {
            current = i;
            machines[i].isr(&twin_usart3, machines[i].user);
        }
    }
}

static void run_machine(void)
{
    machines[current].entry();
    machines[current].done = 1;
    swapcontext(&machines[current].ctx, &scheduler);
}

int main(int argc, char **argv)
{
    if (argc != MACHINES + 7) {
        fprintf(stderr, "usage: twin PLC.so NODE1.so .. NODE5.so OUT_DIR SECONDS FAULT_MASK PHASE_MS DRAW_WORD BACK_WORD\n");
        return 2;
    }
    const char *out = argv[MACHINES + 1];
    uint64_t end_us = (uint64_t)(atof(argv[MACHINES + 2]) * 1e6);
    uint32_t faults = (uint32_t)strtoul(argv[MACHINES + 3], NULL, 0);
    uint32_t phase = (uint32_t)strtoul(argv[MACHINES + 4], NULL, 0);
    uint32_t draw = (uint32_t)strtoul(argv[MACHINES + 5], NULL, 0);
    uint32_t draw_back = (uint32_t)strtoul(argv[MACHINES + 6], NULL, 0);
    void *role = mmap((void *)(uintptr_t)(ROLE_ADDR & ~(PAGE - 1u)), PAGE, PROT_READ | PROT_WRITE,
                      MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);

    if (role == MAP_FAILED) {
        perror("twin: role word page");
        return 2;
    }
    for (int i = 0; i < MACHINES; i++) {
        struct machine *m = &machines[i];
        void *lib = dlopen(argv[1 + i], RTLD_NOW | RTLD_LOCAL);
        char path[4096];

        if (lib == NULL) {
            fprintf(stderr, "twin: %s\n", dlerror());
            return 2;
        }
        m->entry = (int (*)(void))dlsym(lib, "machine_main");
        snprintf(path, sizeof(path), "%s/n%d.log", out, i);
        m->log = fopen(path, "w");
        if (m->entry == NULL || m->log == NULL) {
            fprintf(stderr, "twin: cannot start machine %d\n", i);
            return 2;
        }
        /* In the recorded Renode runs the PLC's clock is about 1.6 ms ahead of the nodes'. */
        m->wake_us = i == 0 ? 0u : NODE_LATE_US;
        m->late_us = m->wake_us;
        m->run_us = BOOT_US;
        getcontext(&m->ctx);
        m->ctx.uc_stack.ss_sp = malloc(STACK_BYTES);
        m->ctx.uc_stack.ss_size = STACK_BYTES;
        makecontext(&m->ctx, run_machine, 0);
    }
    while (clock_us < end_us) {
        int next = -1;

        for (int i = 0; i < MACHINES; i++) {
            if (!machines[i].done && (next < 0 || machines[i].wake_us < machines[next].wake_us)) {
                next = i;
            }
        }
        if (wire_used > 0u && (next < 0 || wire[wire_head].at_us <= machines[next].wake_us)) {
            deliver();
            continue;
        }
        if (next < 0) {
            break;
        }
        if (machines[next].wake_us > clock_us) {
            clock_us = machines[next].wake_us;
        }
        current = next;
        if (next > 0) {
            *(volatile uint32_t *)(uintptr_t)ROLE_ADDR = (uint32_t)next | (faults << 8) | (phase << 16);
            *(volatile uint32_t *)(uintptr_t)(ROLE_ADDR + 4u) = draw;
            *(volatile uint32_t *)(uintptr_t)(ROLE_ADDR + 8u) = draw_back;
        }
        swapcontext(&scheduler, &machines[next].ctx);
    }
    for (int i = 0; i < MACHINES; i++) {
        if (ferror(machines[i].log) != 0 || fclose(machines[i].log) != 0) {
            perror("twin: a log is not whole"); /* a full disk would look like a silent machine */
            return 2;
        }
    }
    return 0;
}
