#include "bus.h"

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>

static const struct device *const bus_uart = DEVICE_DT_GET(DT_NODELABEL(usart3));

static struct bus_byte ring[BUS_RING_LEN];
static uint32_t head;
static uint32_t tail;
static uint32_t dropped;

/* u64.us is microunits of a second and cannot overflow for 585 000 years. */
static uint64_t now_us(void)
{
    return k_cyc_to_us_floor64(k_cycle_get_64());
}

static void push(uint8_t byte)
{
    uint32_t next = (head + 1u) % BUS_RING_LEN;

    if (next == tail) {
        tail = (tail + BUS_RING_DROP) % BUS_RING_LEN;
        dropped += BUS_RING_DROP;
    }
    ring[head].byte = byte;
    ring[head].t_us = now_us();
    head = next;
}

static void bus_isr(const struct device *dev, void *user_data)
{
    ARG_UNUSED(user_data);

    while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
        uint8_t chunk[BUS_FIFO_MAX];
        int got = uart_fifo_read(dev, chunk, sizeof(chunk));

        if (got <= 0) {
            break;
        }
        for (int i = 0; i < got; i++) {
            push(chunk[i]);
        }
    }
    /* Until the source is cleared no further interrupt comes, even for a byte that slipped in
     * after the ready check above. */
    uart_irq_update(dev);
}

int bus_init(void)
{
    if (!device_is_ready(bus_uart)) {
        return -ENODEV;
    }
    uart_irq_callback_user_data_set(bus_uart, bus_isr, NULL);
    uart_irq_rx_enable(bus_uart);
    return 0;
}

size_t bus_drain(struct bus_byte *out, size_t max, uint32_t *dropped_out)
{
    size_t n = 0;
    /* push() moves tail too when the ring is full, so the ISR must not run in between. */
    unsigned int key = irq_lock();

    while (n < max && tail != head) {
        out[n++] = ring[tail];
        tail = (tail + 1u) % BUS_RING_LEN;
    }
    *dropped_out += dropped;
    dropped = 0;
    irq_unlock(key);
    return n;
}

uint64_t bus_tx_frame(const uint8_t *frame, size_t len)
{
    uint64_t started = now_us();

    for (size_t i = 0; i < len; i++) {
        uart_poll_out(bus_uart, frame[i]);
    }
    return started;
}