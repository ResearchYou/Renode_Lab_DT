/* Native test of the halolink transmit path of firmware/src/uplink.c and
 * reference/firmware/src/uplink.c (the Makefile builds it once for each tree).
 *
 * The TXE interrupt of the STM32 USART is a level: it is taken again and again while TX
 * interrupts are enabled and the data register is empty. If a thread leaves TX interrupts on
 * with an empty ring, the handler is re-entered forever and no thread runs again: the flight
 * computer is dead until the end of the run. That happens when a receive interrupt is pending
 * while tx_put() holds its lock: it is taken at the unlock and drains the ring first. The runs
 * hc14-try4-l2, try5-l1 and try5-l2 show it on the reference (HK and ACK stop inside the
 * command burst and never return).
 *
 * The test sends one ACK with a receive interrupt pending at every point where interrupts are
 * enabled and checks that the bytes are out and the TX interrupt is off afterwards. */
#define _GNU_SOURCE
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>

#include "uplink.c"

const struct device test_uart;
struct k_sem dump_tick;

#define USART1_PAGE 0x40011000u
#define STORM 1000

static int failures;
static int lock_depth;
static bool in_isr;
static bool txie;        /* CR1.TXEIE */
static int rx_pending;   /* receive interrupts still to be taken */
static int entries;      /* handler entries in one window */

static void test_irq_window(void)
{
    entries = 0;
    while (lock_depth == 0 && !in_isr && (txie || rx_pending > 0) && entries < STORM) {
        if (rx_pending > 0) {
            rx_pending--;
        }
        entries++;
        in_isr = true;
        halolink_isr(&test_uart, NULL);
        in_isr = false;
    }
}

/* Armed: a higher-priority thread sends ACK 999 when a thread reaches the ring lock, unless a
 * mutex keeps it out. That is the uplink thread waking while telemetry sends a block. */
int test_mutexes_held;
static bool other_thread_ready;

k_spinlock_key_t k_spin_lock(struct k_spinlock *l)
{
    (void)l;
    if (other_thread_ready && test_mutexes_held == 0 && lock_depth == 0) {
        other_thread_ready = false;
        uplink_send_ack(999, 0);
    }
    return lock_depth++;
}
void k_spin_unlock(struct k_spinlock *l, k_spinlock_key_t key)
{
    (void)l;
    lock_depth = key;
    test_irq_window();
}
unsigned int irq_lock(void) { return (unsigned int)lock_depth++; }
void irq_unlock(unsigned int key) { lock_depth = (int)key; test_irq_window(); }
bool k_is_in_isr(void) { return in_isr; }
int uart_irq_update(const struct device *dev) { (void)dev; return 1; }
void uart_irq_tx_enable(const struct device *dev) { (void)dev; txie = true; test_irq_window(); }
void uart_irq_tx_disable(const struct device *dev) { (void)dev; txie = false; }
void uart_irq_rx_enable(const struct device *dev) { (void)dev; }
int uart_irq_callback_user_data_set(const struct device *dev, uart_irq_callback_user_data_t cb,
                                    void *user_data)
{
    (void)dev;
    (void)cb;
    (void)user_data;
    return 0;
}

/* The rest of the firmware, as far as uplink.c calls it. */
uint16_t params_crc(void) { return 0x1234u; }
int params_set(uint32_t arg) { (void)arg; return 0; }
int params_persist(void) { return 0; }
void meteo_request_cal(int32_t c) { (void)c; }
void logbook_add_cmd(uint16_t id, uint8_t op) { (void)id; (void)op; }
void bus_sync_put(uint16_t frame) { (void)frame; }
void sci_post_block(uint16_t block, const int16_t *samples) { (void)block; (void)samples; }
uint32_t sci_backlog(void) { return 0; }
size_t trace_collect(struct halo_trace_event *out, size_t max) { (void)out; (void)max; return 0; }

static void check(const char *what, bool ok)
{
    printf("%s %s\n", ok ? "ok  " : "FAIL", what);
    failures += ok ? 0 : 1;
}

int main(void)
{
    void *page = mmap((void *)(uintptr_t)USART1_PAGE, 4096, PROT_READ | PROT_WRITE,
                      MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
    bool found = false;

    if (page != (void *)(uintptr_t)USART1_PAGE) {
        perror("mmap of the USART1 page");
        return 2;
    }
    *HALOLINK_SR = HALOLINK_SR_TXE; /* the data register is always empty, as in Renode */
    uplink_init();

    uplink_send_ack(1, 0);
    check("ACK with no receive interrupt pending: ring empty, TX interrupt off",
          tx_head == tx_tail && !txie && entries < STORM);

    rx_pending = 1;
    uplink_send_ack(2, 0);
    check("ACK with a receive interrupt pending at the unlock: ring empty, TX interrupt off",
          tx_head == tx_tail && !txie && entries < STORM);

    for (int i = 0; i < 2000; i++) { /* the ring wraps several times */
        rx_pending = i % 3;
        uplink_send_ack((uint16_t)i, 0);
    }
    check("2000 ACKs with 0, 1 or 2 receive interrupts pending",
          tx_head == tx_tail && !txie && entries < STORM);

    /* Two threads: the frame of the first must reach the ring whatever the second does. */
    size_t at = tx_tail;

    other_thread_ready = true;
    uplink_send_ack(77, 0);
    for (size_t i = at; i != tx_tail; i = (i + 1u) % TX_RING_LEN) {
        if (tx_ring[i] == HALO_SYNC && tx_ring[(i + 1u) % TX_RING_LEN] == HALO_T_ACK) {
            found = found || tx_ring[(i + 4u) % TX_RING_LEN] == 77u;
        }
    }
    check("a frame is not overwritten by another thread before it is in the ring", found);
    printf("test_uplink_tx: %d failed\n", failures);
    return failures == 0 ? 0 : 1;
}
