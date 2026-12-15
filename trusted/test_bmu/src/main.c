/* Test BMU: the organiser's chain master. It carries the whole scenario.
 *
 * Timeline (spec section 8): PING 1..4 from 0.3 s every 50 ms (the CMUs boot in about a virtual
 * second), the AUTO_ADDRESS at 0.5 s, then from 1.0 s every 100 ms a SNAPSHOT and 2 ms later a
 * READ_ALL. READ_ONE 2 at 5.0 s, SET_BALANCE module 4 mask 0x1 for 25 (x 0.1 pack minutes) at
 * 13.5 s.
 *
 * The chain runs on one UART and the log on printk, so every line is just a line: the BMU writes
 * one line per decoded record and check_smoke.py decodes the frames from the CMU logs. Upon a
 * SNAPSHOT every CMU latches and holds that latch, and each READ_ALL then carries one record per
 * CMU, so a late READ_ALL still reports the latch its SNAPSHOT took.
 */
#include <string.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "common/chain_frame.h"
#include "common/pack_model.h"

#define ROLE_ADDRESS 0x080FC000UL
#define PING_FROM_MS 300
#define PING_EVERY_MS 50
#define PING_COUNT 4
#define AUTO_AT_MS 500
#define SNAP_FROM_MS 1000
#define SNAP_EVERY_MS 100
#define READ_ALL_DELAY_MS 2
#define READ_ONE_AT_MS 5000
#define READ_ONE_ADDR 2
#define BALANCE_AT_MS 13500
#define BALANCE_ADDR 4
#define BALANCE_MASK 0x1
#define BALANCE_MINUTES10 25
#define END_MS 19900
#define FRAME_GAP_US 1000

struct rxrec {
    uint8_t n;
    uint8_t d[CHAIN_MAX_FRAME];
};

K_MSGQ_DEFINE(rxq, sizeof(struct rxrec), 32, 4);

static const struct device *const chain_dev = DEVICE_DT_GET(DT_NODELABEL(usart3));
static uint32_t rx_last_us;
static size_t rx_got;
static uint8_t rx_buf[CHAIN_MAX_FRAME];

static inline uint32_t now_us(void)
{
    return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static void send(uint8_t cmd, uint8_t addr, const uint8_t *p, size_t n)
{
    uint8_t f[CHAIN_MAX_FRAME];
    size_t len = chain_frame_build(cmd, addr, p, n, f);

    for (size_t i = 0; i < len; i++) {
        uart_poll_out(chain_dev, f[i]);
    }
}

static void log_record(const struct chain_record *r)
{
    if (r->addr == 1) {
        printk("REC addr=%u seq=%u mv=%u %u %u %u dc=%d %d st=%u da=%d v10=%u\n", r->addr, r->seq,
               r->mv[0], r->mv[1], r->mv[2], r->mv[3], r->ddegc[0], r->ddegc[1], r->status,
               r->pack_da, r->pack_10mv);
    } else {
        printk("REC addr=%u seq=%u mv=%u %u %u %u dc=%d %d st=%u\n", r->addr, r->seq, r->mv[0],
               r->mv[1], r->mv[2], r->mv[3], r->ddegc[0], r->ddegc[1], r->status);
    }
}

/* An answer: an error of its own, a counter echo, or records back to back (READ_ALL). */
static void answer(const uint8_t *f, size_t len)
{
    struct chain_frame fr;
    struct chain_record r;

    if (chain_frame_parse(f, len, &fr) != 0 || (fr.cmd & 0x80u) == 0) {
        return;
    }
    switch (fr.cmd & 0x7Fu) {
    case CHAIN_CMD_READ_ALL:
        /* Records travel up in the order 4, 3, 2, 1; CMU 1's is the 19-byte one. */
        for (size_t n = 0; n < fr.payload_len;) {
            size_t len = fr.payload[n] == 1 ? CHAIN_RECORD_SHUNT_LEN : CHAIN_RECORD_LEN;

            if (n + len > fr.payload_len || chain_rec_decode(fr.payload + n, len, &r) != 0) {
                break;
            }
            log_record(&r);
            n += len;
        }
        break;
    case CHAIN_CMD_READ_ONE:
        if (chain_rec_decode(fr.payload, fr.payload_len, &r) == 0) {
            log_record(&r);
        }
        break;
    default:
        printk("RSP cmd=%u addr=%u st=%u\n", fr.cmd & 0x7Fu, fr.addr, fr.payload[0]);
        break;
    }
}

static void rx_thread(void *a, void *b, void *c)
{
    struct rxrec r;

    ARG_UNUSED(a);
    ARG_UNUSED(b);
    ARG_UNUSED(c);
    while (true) {
        k_msgq_get(&rxq, &r, K_FOREVER);
        answer(r.d, r.n);
    }
}

K_THREAD_DEFINE(rx_id, 1024, rx_thread, NULL, NULL, NULL, 8, 0, 0);

/* A whole frame ends once it is valid, or at the quiet gap after a broken one. */
static void rx_byte(uint8_t b)
{
    uint32_t t = now_us();
    size_t got = rx_got;

    if (got != 0 && (t - rx_last_us > FRAME_GAP_US || got >= CHAIN_MAX_FRAME)) {
        got = 0;
    }
    rx_last_us = t;
    rx_buf[got++] = b;
    rx_got = got;
    if (got <= CHAIN_MIN_LEN || chain_frame_parse(rx_buf, got, NULL) != 0) {
        return;
    }
    rx_got = 0;
    struct rxrec r = {.n = (uint8_t)got};

    memcpy(r.d, rx_buf, got);
    k_msgq_put(&rxq, &r, K_NO_WAIT);
}

static void isr(const struct device *dev, void *user)
{
    uint8_t b;

    ARG_UNUSED(user);
    while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
        if (uart_fifo_read(dev, &b, 1) != 1) {
            break;
        }
        rx_byte(b);
    }
}

int main(void)
{
    static const struct uart_config cfg = {
        .baudrate = 115200,
        .parity = UART_CFG_PARITY_NONE,
        .stop_bits = UART_CFG_STOP_BITS_1,
        .data_bits = UART_CFG_DATA_BITS_8,
        .flow_ctrl = UART_CFG_FLOW_CTRL_NONE,
    };
    uint32_t role = 0;
    uint8_t v;

    memcpy(&role, (const void *)ROLE_ADDRESS, sizeof(role));
    if ((role & 0xFFu) != 0) {
        printk("C BADROLE %u\n", role & 0xFFu);
        return 0;
    }
    if (!device_is_ready(chain_dev) || uart_configure(chain_dev, &cfg) != 0) {
        printk("C NOFORMAT DOWN\n");
        return 0;
    }
    uart_irq_callback_user_data_set(chain_dev, isr, NULL);
    uart_irq_rx_enable(chain_dev);
    printk("C READY\n");
    while (k_uptime_get_32() < AUTO_AT_MS) {
        k_sleep(K_MSEC(10));
    }
    {
        uint8_t next = 1;

        send(CHAIN_CMD_AUTO_ADDRESS, 0, &next, 1);
    }
    for (int i = 0; i < PING_COUNT; i++) {
        uint8_t hop = 0;

        k_sleep(K_MSEC(PING_EVERY_MS));
        v = (uint8_t)(i + 1);
        send(CHAIN_CMD_PING, v, &hop, 1);
    }
    k_sleep(K_MSEC(SNAP_FROM_MS - AUTO_AT_MS - PING_COUNT * PING_EVERY_MS));

    /* Every 100 ms until the smoke ends: SNAPSHOT, then READ_ALL 2 ms later; at 5.0 s a READ_ONE
     * goes out next to the SNAPSHOT, at 13.5 s the SET_BALANCE. */
    const uint8_t p[2] = {BALANCE_MASK, BALANCE_MINUTES10};
    uint32_t at_ms = SNAP_FROM_MS;

    while (at_ms < END_MS) {
        send(CHAIN_CMD_SNAPSHOT, 0, NULL, 0);
        if (at_ms == BALANCE_AT_MS) {
            send(CHAIN_CMD_SET_BALANCE, BALANCE_ADDR, p, sizeof(p));
        }
        if (at_ms == READ_ONE_AT_MS) {
            send(CHAIN_CMD_READ_ONE, READ_ONE_ADDR, NULL, 0);
        }
        k_sleep(K_MSEC(READ_ALL_DELAY_MS));
        send(CHAIN_CMD_READ_ALL, 0, NULL, 0);
        k_sleep(K_MSEC(SNAP_EVERY_MS - READ_ALL_DELAY_MS - 1));
        at_ms += SNAP_EVERY_MS;
    }
    while (true) {
        k_sleep(K_SECONDS(1));
    }
    return 0;
}