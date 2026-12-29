#include "pg_node.h"

#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>

static const struct device *port_uart[PG_PORTS];

static uint8_t ring[PG_PORTS][PG_RING_LEN];
static uint32_t ring_head[PG_PORTS];
static uint32_t ring_tail[PG_PORTS];

static struct pg_parser parser[PG_PORTS];

static uint8_t tx_frames[PG_TX_FRAMES][PG_MAX_FRAME];
static uint8_t tx_len[PG_TX_FRAMES];
static uint8_t tx_port[PG_TX_FRAMES];
static uint32_t tx_head;
static uint32_t tx_tail;

uint64_t pg_now_us(void)
{
    return k_cyc_to_us_floor64(k_cycle_get_64());
}

static void net_isr(const struct device *dev, void *user_data)
{
    unsigned port = (unsigned)(uintptr_t)user_data;

    while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
        uint8_t chunk[32];
        int got = uart_fifo_read(dev, chunk, sizeof(chunk));

        if (got <= 0) {
            break;
        }
        unsigned int key = irq_lock();

        for (int i = 0; i < got; i++) {
            uint32_t next = (ring_head[port] + 1u) % PG_RING_LEN;

            if (next == ring_tail[port]) {
                ring_tail[port] = (ring_tail[port] + 1u) % PG_RING_LEN;
            }
            ring[port][ring_head[port]] = chunk[i];
            ring_head[port] = next;
        }
        irq_unlock(key);
    }
    uart_irq_update(dev);
}

void pg_node_add_port(unsigned port, const struct device *dev)
{
    pg_parser_init(&parser[port]);
    if (!device_is_ready(dev)) {
        return;
    }
    port_uart[port] = dev;
    uart_irq_callback_user_data_set(dev, net_isr, (void *)(uintptr_t)port);
    uart_irq_rx_enable(dev);
}

void pg_node_init(void)
{
    pg_node_add_port(0u, DEVICE_DT_GET(DT_NODELABEL(usart1)));
}

bool pg_node_poll_rx_port(unsigned port, struct pg_frame *f, uint8_t *out)
{
    for (;;) {
        uint8_t byte;

        if (ring_tail[port] == ring_head[port]) {
            return false;
        }
        byte = ring[port][ring_tail[port]];
        ring_tail[port] = (ring_tail[port] + 1u) % PG_RING_LEN;
        if (pg_parser_feed(&parser[port], byte, f)) {
            memcpy(out, f->payload, f->payload_len);
            f->payload = out;
            return true;
        }
    }
}

bool pg_node_poll_rx(struct pg_frame *f, uint8_t *out)
{
    return pg_node_poll_rx_port(0u, f, out);
}

void pg_node_tx_frame_port(unsigned port, const uint8_t *bytes, size_t len)
{
    uint32_t next = (tx_head + 1u) % PG_TX_FRAMES;

    if (next == tx_tail || len > PG_MAX_FRAME) {
        return;
    }
    memcpy(tx_frames[tx_head], bytes, len);
    tx_len[tx_head] = (uint8_t)len;
    tx_port[tx_head] = (uint8_t)port;
    tx_head = next;
}

void pg_node_tx_frame(const uint8_t *bytes, size_t len)
{
    pg_node_tx_frame_port(0u, bytes, len);
}

bool pg_node_tx_pending(void)
{
    return tx_tail != tx_head;
}

void pg_node_tx_pop(void)
{
    const struct device *dev = port_uart[tx_port[tx_tail]];

    for (uint8_t i = 0; dev != NULL && i < tx_len[tx_tail]; i++) {
        uart_poll_out(dev, tx_frames[tx_tail][i]);
    }
    tx_tail = (tx_tail + 1u) % PG_TX_FRAMES;
}
