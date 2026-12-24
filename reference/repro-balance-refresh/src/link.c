/* The two UART links of the BMU: RX rings with per-byte timestamps and the frame reader.
 *
 * Chain: USART3 (PB10/PB11) to CMU 1. PDU: USART1 (PB6/PB7) to n5. Both 115200 8N1; USART2 is
 * the log. The UART interrupt only stores bytes and their arrival time in a ring; the frame
 * reader runs in thread context (link_poll / link_pop) and splits the stream on sync, length
 * and the 1 ms quiet gap after a broken frame, like the CMUs do.
 */
#include <string.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>

#include "chain.h"
#include "link.h"

#define RING_SIZE 2048u
#define FRAME_GAP_US 1000u

struct ring {
    uint8_t data[RING_SIZE];
    uint32_t t_us[RING_SIZE];
    volatile uint32_t head; /* written by the ISR */
    volatile uint32_t tail; /* written by the reader */
};

struct reader {
    uint8_t buf[CHAIN_MAX_FRAME];
    size_t got;
    uint32_t last_us;
};

static struct ring chain_ring;
static struct ring pdu_ring;
static struct reader chain_reader;
static struct reader pdu_reader;
static struct k_spinlock ring_lock;

static const struct device *const chain_dev = DEVICE_DT_GET(DT_NODELABEL(usart3));
static const struct device *const pdu_dev = DEVICE_DT_GET(DT_NODELABEL(usart1));

static inline uint32_t now_us(void)
{
    return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static void ring_put(struct ring *r, uint8_t b, uint32_t t)
{
    k_spinlock_key_t key = k_spin_lock(&ring_lock);
    uint32_t head = r->head;

    if (head - r->tail < RING_SIZE) {
        r->data[head % RING_SIZE] = b;
        r->t_us[head % RING_SIZE] = t;
        r->head = head + 1u;
    }
    k_spin_unlock(&ring_lock, key);
}

static bool ring_get(struct ring *r, uint8_t *b, uint32_t *t)
{
    k_spinlock_key_t key = k_spin_lock(&ring_lock);
    bool ok = r->tail != r->head;

    if (ok) {
        uint32_t tail = r->tail;

        *b = r->data[tail % RING_SIZE];
        *t = r->t_us[tail % RING_SIZE];
        r->tail = tail + 1u;
    }
    k_spin_unlock(&ring_lock, key);
    return ok;
}

static void uart_isr(const struct device *dev, void *user)
{
    struct ring *r = user;
    uint8_t b;

    while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
        if (uart_fifo_read(dev, &b, 1) != 1) {
            break;
        }
        ring_put(r, b, now_us());
    }
}

/* Feed one byte to a frame reader; returns a full frame length in out, else 0. */
static size_t feed(struct reader *rd, uint8_t b, uint32_t t, uint8_t *out, size_t cap)
{
    if (rd->got > 0 && (t - rd->last_us > FRAME_GAP_US || rd->got >= CHAIN_MAX_FRAME)) {
        rd->got = 0; /* broken frame: drop it and resync on the next 0xA5 */
    }
    if (rd->got == 0) {
        if (b != CHAIN_SYNC) {
            return 0;
        }
        rd->buf[rd->got++] = b;
        rd->last_us = t;
        return 0;
    }
    rd->last_us = t;
    rd->buf[rd->got++] = b;
    if (rd->got == 2u) {
        size_t len = rd->buf[1];

        if (len < CHAIN_MIN_LEN || len > CHAIN_MIN_LEN + CHAIN_MAX_PAYLOAD) {
            /* Not a frame header; resync on this byte if it is itself a sync. */
            rd->got = 0;
            if (b == CHAIN_SYNC) {
                rd->buf[0] = b;
                rd->got = 1;
            }
        }
        return 0;
    }
    if (rd->got >= 2u) {
        size_t total = (size_t)rd->buf[1] + 4u;

        if (rd->got >= total) {
            if (total <= cap && frame_parse(rd->buf, total, NULL) == 0) {
                memcpy(out, rd->buf, total);
                rd->got = 0;
                return total;
            }
            /* Bad CRC: log it and keep looking for a sync inside. */
            rd->got = 0;
            if (b == CHAIN_SYNC) {
                rd->buf[0] = b;
                rd->got = 1;
            }
        }
    }
    return 0;
}

static size_t ring_pop_frame(struct ring *r, struct reader *rd, uint8_t *out, size_t cap)
{
    uint8_t b;
    uint32_t t;
    size_t n = 0;

    while (ring_get(r, &b, &t)) {
        size_t got = feed(rd, b, t, out, cap);

        if (got > 0) {
            n = got;
        }
    }
    return n;
}

size_t link_chain_pop(uint8_t *buf, size_t cap)
{
    return ring_pop_frame(&chain_ring, &chain_reader, buf, cap);
}

size_t link_pdu_pop(uint8_t *buf, size_t cap)
{
    return ring_pop_frame(&pdu_ring, &pdu_reader, buf, cap);
}

const struct device *link_chain_dev(void)
{
    return chain_dev;
}

const struct device *link_pdu_dev(void)
{
    return pdu_dev;
}

int link_init(void)
{
    static const struct uart_config cfg = {
        .baudrate = 115200,
        .parity = UART_CFG_PARITY_NONE,
        .stop_bits = UART_CFG_STOP_BITS_1,
        .data_bits = UART_CFG_DATA_BITS_8,
        .flow_ctrl = UART_CFG_FLOW_CTRL_NONE,
    };

    if (!device_is_ready(chain_dev) || uart_configure(chain_dev, &cfg) != 0) {
        return -1;
    }
    if (!device_is_ready(pdu_dev) || uart_configure(pdu_dev, &cfg) != 0) {
        return -1;
    }
    uart_irq_callback_user_data_set(chain_dev, uart_isr, &chain_ring);
    uart_irq_rx_enable(chain_dev);
    uart_irq_callback_user_data_set(pdu_dev, uart_isr, &pdu_ring);
    uart_irq_rx_enable(pdu_dev);
    return 0;
}