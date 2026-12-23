#include "pg_node.h"

#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>

static const struct device *const net_uart = DEVICE_DT_GET(DT_NODELABEL(usart1));

static uint8_t ring[PG_RING_LEN];
static uint32_t ring_head;
static uint32_t ring_tail;

static struct pg_parser parser;

static uint8_t tx_frames[PG_TX_FRAMES][PG_MAX_FRAME];
static uint8_t tx_len[PG_TX_FRAMES];
static uint32_t tx_head;
static uint32_t tx_tail;

uint64_t pg_now_us(void)
{
    return k_cyc_to_us_floor64(k_cycle_get_64());
}

static void net_isr(const struct device *dev, void *user_data)
{
    ARG_UNUSED(user_data);

    while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
        uint8_t chunk[32];
        int got = uart_fifo_read(dev, chunk, sizeof(chunk));

        if (got <= 0) {
            break;
        }
        unsigned int key = irq_lock();

        for (int i = 0; i < got; i++) {
            uint32_t next = (ring_head + 1u) % PG_RING_LEN;

            if (next == ring_tail) {
                ring_tail = (ring_tail + 1u) % PG_RING_LEN;
            }
            ring[ring_head] = chunk[i];
            ring_head = next;
        }
        irq_unlock(key);
    }
    uart_irq_update(dev);
}

void pg_node_init(void)
{
    pg_parser_init(&parser);
    if (!device_is_ready(net_uart)) {
        return;
    }
    uart_irq_callback_user_data_set(net_uart, net_isr, NULL);
    uart_irq_rx_enable(net_uart);
}

bool pg_node_poll_rx(struct pg_frame *f, uint8_t *out)
{
    for (;;) {
        uint8_t byte;

        if (ring_tail == ring_head) {
            return false;
        }
        byte = ring[ring_tail];
        ring_tail = (ring_tail + 1u) % PG_RING_LEN;
        if (pg_parser_feed(&parser, byte, f)) {
            memcpy(out, f->payload, f->payload_len);
            f->payload = out;
            return true;
        }
    }
}

void pg_node_tx_frame(const uint8_t *bytes, size_t len)
{
    uint32_t next = (tx_head + 1u) % PG_TX_FRAMES;

    if (next == tx_tail || len > PG_MAX_FRAME) {
        return;
    }
    memcpy(tx_frames[tx_head], bytes, len);
    tx_len[tx_head] = (uint8_t)len;
    tx_head = next;
}

bool pg_node_tx_pending(void)
{
    return tx_tail != tx_head;
}

void pg_node_tx_pop(void)
{
    for (uint8_t i = 0; i < tx_len[tx_tail]; i++) {
        uart_poll_out(net_uart, tx_frames[tx_tail][i]);
    }
    tx_tail = (tx_tail + 1u) % PG_TX_FRAMES;
}