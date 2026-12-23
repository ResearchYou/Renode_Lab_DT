#include "bus_uart.h"

#include <errno.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>

#define SEND_GUARD_US 20u /* margin over T3.5: a sender's last byte arrives after its send */
#define TX_SETTLE_US 100u /* Renode hands a sent byte to the other machines a little late */
#define READ_SLICE_US 500u /* sleep step while a frame is coming in */

static const struct device *const bus_uart = DEVICE_DT_GET(DT_NODELABEL(usart3));

/* The channel from the interrupt to the reader: every byte, stamped. */
K_MSGQ_DEFINE(rx_queue, sizeof(struct bus_byte), BUS_MSGQ_LEN, 4);

static uint64_t last_rx_us;

/* u64.us is microunits of a second and cannot overflow for 585 000 years. */
static uint64_t now_us(void)
{
    return k_cyc_to_us_floor64(k_cycle_get_64());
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
        /* Renode delivers back-to-back bytes at one instant: they share one stamp. */
        uint64_t t_us = now_us();

        for (int i = 0; i < got; i++) {
            struct bus_byte b = {chunk[i], t_us};

            /* A full queue loses the byte; the frame checksum then rejects the frame. */
            (void)k_msgq_put(&rx_queue, &b, K_NO_WAIT);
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

uint64_t bus_last_rx_us(void)
{
    return last_rx_us;
}

uint64_t bus_silence_us(uint64_t now)
{
    if (last_rx_us == 0u) {
        return UINT64_MAX;
    }
    return now > last_rx_us ? now - last_rx_us : 0u;
}

void bus_flush(void)
{
    k_msgq_purge(&rx_queue);
}

bool bus_pop(struct bus_byte *out)
{
    if (k_msgq_get(&rx_queue, out, K_NO_WAIT) != 0) {
        return false;
    }
    if (out->t_us > last_rx_us) {
        last_rx_us = out->t_us;
    }
    return true;
}

bool bus_drop_byte(void)
{
    struct bus_byte b;

    return bus_pop(&b);
}

uint64_t bus_send(const uint8_t *frame, size_t len)
{
    while (bus_silence_us(now_us()) < BUS_T35_US + SEND_GUARD_US) {
        k_usleep(READ_SLICE_US);
    }
    uint64_t started = now_us();

    for (size_t i = 0; i < len; i++) {
        uart_poll_out(bus_uart, frame[i]);
    }
    /* The loop may run again at once: let the last byte reach the other machines before they
     * are asked whether the bus is quiet again. */
    k_usleep(TX_SETTLE_US);
    return started;
}

size_t bus_read_frame(uint8_t *buf, size_t max, uint64_t timeout_us, bool *broken)
{
    struct bus_byte b;
    size_t n = 0u;
    uint64_t last_us = 0u;
    uint64_t give_up = now_us() + timeout_us;

    *broken = false;
    for (;;) {
        bool seen = bus_pop(&b);

        if (seen) {
            if (n > 0u) {
                if (b.t_us - last_us >= BUS_T35_US) {
                    return n; /* next frame: the caller reads it */
                }
                if (b.t_us - last_us > BUS_T15_US) {
                    *broken = true;
                }
            }
            last_us = b.t_us;
            if (n == max) {
                return n;
            }
            buf[n++] = b.byte;
        } else if (n > 0u && now_us() - last_us >= BUS_T35_US) {
            return n;
        } else if (now_us() >= give_up) {
            return n;
        } else {
            k_usleep(READ_SLICE_US);
        }
    }
}