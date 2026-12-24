/* SkyPatch reference station radio driver (adapted from trusted/teststation/src/main.c). */
#include "radio.h"

#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>

#define RING_LEN 16384u
#define RX_CHUNK 32u
#define BYTE_TIME_US 100u
#define TICK_US 500u
#define QUIET_US 4000u
#define TX_SLOT_US 8000u
#define STATION_ID_MAX 3u
#define ROLE_ADDR 0x080FC000u
#define BOOT_TIME_ADDR 0x08010000u
#define BOOT_TIME_MAGIC 0x53504254u

static const struct device *const radio = DEVICE_DT_GET(DT_NODELABEL(usart3));
static uint8_t ring[RING_LEN];
static volatile uint32_t ring_head;
static volatile uint32_t ring_tail;
static struct sp_parser parser;
static uint8_t frame_copy[SP_MAX_PAYLOAD];

static K_SEM_DEFINE(rx_sem, 0, 1);

static uint8_t self_id;
static uint8_t seq_next;
static uint8_t last_winner;
static uint64_t last_rx_us;
static uint64_t boot_base_us;

static uint8_t tx_pending_buf[SP_MAX_FRAME];
static size_t tx_pending_len;
static bool tx_pending;
static uint64_t tx_pending_since;
static uint8_t tx_pending_type;

volatile uint8_t radio_last_sent_type;
volatile uint64_t radio_last_sent_us;

uint64_t radio_now_us(void)
{
    return boot_base_us + (uint64_t)k_uptime_get() * 1000u;
}

static void radio_irq_handler(const struct device *dev, void *user_data)
{
    uint8_t chunk[RX_CHUNK];
    int got;

    ARG_UNUSED(user_data);
    while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
        got = uart_fifo_read(dev, chunk, sizeof(chunk));
        if (got <= 0) {
            break;
        }
        last_rx_us = radio_now_us();
        for (int i = 0; i < got; i++) {
            uint32_t next = (ring_head + 1u) % RING_LEN;

            if (next == ring_tail) {
                ring_tail = (ring_tail + 1u) % RING_LEN;
            }
            ring[ring_head] = chunk[i];
            ring_head = next;
        }
        k_sem_give(&rx_sem);
    }
}

void radio_init(void)
{
    uint32_t magic;
    uint32_t base;

    self_id = (uint8_t)(*(const volatile uint32_t *)(uintptr_t)ROLE_ADDR & 0xFFu);
    if (self_id == 0u || self_id > STATION_ID_MAX) {
        self_id = SP_ADDR_STATION_MIN;
    }
    magic = *(const volatile uint32_t *)(uintptr_t)BOOT_TIME_ADDR;
    base = *(const volatile uint32_t *)(uintptr_t)(BOOT_TIME_ADDR + 4u);
    boot_base_us = (magic == BOOT_TIME_MAGIC) ? base : 0u;
    sp_parser_init(&parser);
    (void)uart_irq_callback_user_data_set(radio, radio_irq_handler, NULL);
    uart_irq_rx_enable(radio);
}

bool radio_poll_frame(struct sp_frame *f)
{
    for (;;) {
        uint8_t byte;

        if (ring_tail == ring_head) {
            return false;
        }
        byte = ring[ring_tail];
        ring_tail = (ring_tail + 1u) % RING_LEN;
        if (sp_parser_feed(&parser, byte, f)) {
            memcpy(frame_copy, f->payload, f->len);
            f->payload = frame_copy;
            if (f->src >= SP_ADDR_STATION_MIN && f->src <= STATION_ID_MAX) {
                last_winner = f->src;
            } else if (f->type == SP_T_DATA && f->dst >= SP_ADDR_STATION_MIN &&
                       f->dst <= STATION_ID_MAX) {
                last_winner = f->dst;
            }
            return true;
        }
    }
}

void radio_queue_frame(uint8_t dst, uint8_t type, const uint8_t *payload, size_t len)
{
    size_t n;

    if (tx_pending) {
        if (type == SP_T_HELLO) {
            return; /* a queued answer wins over a HELLO */
        }
        if (tx_pending_type == SP_T_RESULT || tx_pending_type == SP_T_CONFIRMED) {
            /* A pending RESULT/CONFIRMED is never overwritten by a later GET: a downgrade or
             * forged rejection answered during a download must leave the radio. */
            return;
        } else if (tx_pending_type == SP_T_GET) {
            if (type == SP_T_RESULT || type == SP_T_CONFIRMED) {
                tx_pending = false;
            } else {
                return;
            }
        } else {
            tx_pending = false;
        }
    }
    n = sp_frame_build(dst, self_id, type, seq_next++, payload, len, tx_pending_buf,
                       sizeof(tx_pending_buf));
    if (n == 0u) {
        return;
    }
    tx_pending_len = n;
    tx_pending_type = type;
    tx_pending = true;
    tx_pending_since = radio_now_us();
}

void radio_tx_maybe(uint64_t now_us)
{
    uint8_t rank;
    uint64_t base;

    if (!tx_pending) {
        return;
    }
    base = last_rx_us + QUIET_US;
    if (now_us < base) {
        return;
    }
    if (tx_pending_since > base) {
        base = tx_pending_since;
    }
    rank = (uint8_t)((self_id + 3u - last_winner - 1u) % 3u);
    if (now_us < base + (uint64_t)rank * TX_SLOT_US) {
        return;
    }
    tx_pending = false;
    radio_last_sent_type = tx_pending_type;
    radio_last_sent_us = now_us;
    for (size_t i = 0; i < tx_pending_len; i++) {
        uart_poll_out(radio, tx_pending_buf[i]);
    }
    {
        uint32_t ticks = ((uint32_t)tx_pending_len * BYTE_TIME_US + TICK_US - 1u) / TICK_US;

        k_sleep(K_TICKS(ticks > 0u ? ticks : 1u));
    }
    last_winner = self_id;
}

bool radio_tx_pending(void)
{
    return tx_pending;
}

uint64_t radio_next_deadline_us(uint64_t now_us)
{
    uint64_t wake = now_us + 1000000u;

    (void)now_us;
    if (tx_pending) {
        uint64_t base = last_rx_us + QUIET_US;
        uint8_t rank = (uint8_t)((self_id + 3u - last_winner - 1u) % 3u);
        uint64_t ready;

        if (tx_pending_since > base) {
            base = tx_pending_since;
        }
        ready = base + (uint64_t)rank * TX_SLOT_US;
        if (ready < wake) {
            wake = ready;
        }
    }
    return wake;
}