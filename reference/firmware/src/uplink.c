#include "halo.h"

#include <stdbool.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "log_share.h"

/* USART1 of the STM32F407: status and data registers for the handler's drain loop. */
#define HALOLINK_SR ((volatile uint32_t *)(0x40011000u + 0x00u))
#define HALOLINK_DR ((volatile uint32_t *)(0x40011000u + 0x04u))
#define HALOLINK_SR_RXNE (1u << 5)
#define HALOLINK_SR_TXE (1u << 7)

#define TX_RING_LEN 12288u
#define RX_Q_LEN 24u /* a script block is 16 commands; half as many again to spare */

static const struct device *const link_uart = DEVICE_DT_GET(DT_NODELABEL(usart1));

/* One received frame under construction. The handler fills rx_buf, checks the CRC and then
 * puts the completed frame into the rx queue; the uplink thread parses it and executes it. */
struct rx_frame {
    uint8_t type;
    uint16_t len;
    uint8_t payload[HALO_SCI_LEN];
};

static struct rx_frame rx;
static uint16_t rx_crc;
static size_t rx_have;
static uint8_t rx_state;
static uint16_t cmd_count;

/* Frames waiting for the uplink thread. The handler copies the finished frame into the queue
 * (K_NO_WAIT): a CMD, a SYNC or a SCI block costs the interrupt handler one memcpy only. */
K_MSGQ_DEFINE(rx_q, sizeof(struct rx_frame), RX_Q_LEN, 4);

/* Transmit ring shared by the telemetry thread (SCI_OUT) and the receiver (ACK, LOG, TRACE).
 * Both append complete frames; the interrupt handler drains the ring on TXE. */
static uint8_t tx_ring[TX_RING_LEN];
static size_t tx_head;
static size_t tx_tail;
static struct k_spinlock tx_spin;
static struct k_sem tx_space;

enum { RX_IDLE = 0, RX_TYPE, RX_LEN_LO, RX_LEN_HI, RX_BODY, RX_CRC, RX_CRC_LO };

static void halolink_isr(const struct device *dev, void *user_data);

static size_t tx_free_locked(void)
{
    return TX_RING_LEN - 1u - (tx_tail + TX_RING_LEN - tx_head) % TX_RING_LEN;
}

/* Append one whole frame to the transmit ring. Returns false when the ring has no room (an
 * ISR caller drops the frame; a thread caller may pass wait=true to wait for space). */
static bool tx_put(const uint8_t *frame, size_t len, bool wait)
{
    for (;;) {
        k_spinlock_key_t key = k_spin_lock(&tx_spin);
        size_t room = tx_free_locked();

        if (len <= room) {
            size_t tail = tx_tail;

            for (size_t i = 0; i < len; i++) {
                tx_ring[(tail + i) % TX_RING_LEN] = frame[i];
            }
            tx_tail = (tail + len) % TX_RING_LEN;
            /* Enable TX inside the critical section: a receive interrupt that is pending here
             * runs at the unlock, drains the ring and disables TX. Enabling it after that would
             * leave the TXE interrupt on with an empty ring. */
            uart_irq_tx_enable(link_uart);
            k_spin_unlock(&tx_spin, key);
            return true;
        }
        k_spin_unlock(&tx_spin, key);
        if (!wait) {
            return false;
        }
        k_sem_take(&tx_space, K_MSEC(50));
    }
}

/* Frame builders. Threads share tx_frame_thread, so tx_frame_lock keeps one of them from
 * overwriting a frame another has built and not yet put into the ring. The interrupt handler
 * has its own small buffer (ACK, LOG and TRACE fit) and never takes the lock. */
static uint8_t tx_frame_thread[HALO_MAX_FRAME];
static uint8_t tx_frame_isr[HALO_OVERHEAD + HALO_TRACE_MAX_LEN];
K_MUTEX_DEFINE(tx_frame_lock);

void halolink_send(uint8_t type, const uint8_t *payload, size_t len)
{
    bool isr = k_is_in_isr();
    uint8_t *frame = isr ? tx_frame_isr : tx_frame_thread;
    size_t cap = isr ? sizeof(tx_frame_isr) : sizeof(tx_frame_thread);
    size_t n;

    if (!isr) {
        k_mutex_lock(&tx_frame_lock, K_FOREVER);
    }
    n = halo_frame_build(type, payload, len, frame, cap);
    if (n > 0u) {
        tx_put(frame, n, !isr);
    }
    if (!isr) {
        k_mutex_unlock(&tx_frame_lock);
    }
}

void uplink_send_ack(uint16_t id, uint8_t status)
{
    struct halo_ack a = {.id = id, .status = status, .param_crc = params_crc()};
    uint8_t payload[HALO_ACK_LEN];

    halo_ack_pack(&a, payload);
    halolink_send(HALO_T_ACK, payload, sizeof(payload));
}

static void send_trace(void)
{
    static uint8_t payload[HALO_TRACE_MAX_LEN];
    struct halo_trace_event events[HALO_TRACE_MAX];
    size_t count = trace_collect(events, HALO_TRACE_MAX);

    payload[0] = (uint8_t)count;
    for (size_t i = 0; i < HALO_TRACE_MAX; i++) {
        struct halo_trace_event e;

        if (count > 0u) {
            e = events[i < count ? i : count - 1u];
        } else {
            e = (struct halo_trace_event){.t_us = 0u, .kind = HALO_KIND_SWITCH_IN,
                                          .thread = HALO_TID_IDLE, .arg = 0u};
        }
        halo_trace_event_pack(&e, payload + 1u + i * HALO_TRACE_EVENT_LEN);
    }
    halolink_send(HALO_T_TRACE, payload, 1u + HALO_TRACE_EVENT_LEN * HALO_TRACE_MAX);
}

/* Execute one CMD frame in the uplink thread: PARAM_SET writes the configuration image and
 * recomputes its CRC-32, CAL, DUMP_LOG and TRACE are carried out before the ACK. */
static void execute_cmd(const struct halo_cmd *m)
{
    uint8_t status = HALO_STATUS_OK;

    switch (m->op) {
    case HALO_OP_NOP:
        break;
    case HALO_OP_PARAM_SET:
        status = (uint8_t)params_set(m->arg);
        if (status == HALO_STATUS_OK) {
            params_persist();
        }
        break;
    case HALO_OP_CAL:
        meteo_request_cal((int32_t)m->arg);
        break;
    case HALO_OP_DUMP_LOG:
        k_sem_give(&dump_tick);
        break;
    case HALO_OP_TRACE:
        send_trace();
        break;
    default:
        status = HALO_STATUS_BAD_OP;
        break;
    }
    cmd_count++;
    logbook_add_cmd(m->id, m->op);
    uplink_send_ack(m->id, status);
}

/* Parse and act on one frame. Runs in the uplink thread, never in the interrupt handler. */
static void handle_frame(const struct rx_frame *f)
{
    if (f->type == HALO_T_SYNC && f->len == HALO_SYNC_LEN) {
        struct halo_sync s;

        if (halo_sync_unpack(f->payload, f->len, &s) == 0) {
            bus_sync_put(s.frame);
        }
    } else if (f->type == HALO_T_CMD && f->len == HALO_CMD_LEN) {
        struct halo_cmd m;

        if (halo_cmd_unpack(f->payload, f->len, &m) == 0) {
            execute_cmd(&m);
        }
    } else if (f->type == HALO_T_SCI) {
        struct halo_sci_hdr hdr;

        if (halo_sci_hdr_unpack(f->payload, HALO_SCI_HDR_LEN, &hdr) == 0 &&
            hdr.n == HALO_SCI_MAX && f->len == HALO_SCI_LEN) {
            sci_post_block(hdr.block, (const int16_t *)(f->payload + HALO_SCI_HDR_LEN));
        }
    }
}

/* The uplink thread: waits for whole frames the halolink handler has queued and executes them.
 * It runs below bus_sched (priority 4), so a burst of commands costs bus_sched nothing. */
void uplink_thread(void *p1, void *p2, void *p3)
{
    struct rx_frame f;

    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    for (;;) {
        if (k_msgq_get(&rx_q, &f, K_FOREVER) != 0) {
            continue;
        }
        handle_frame(&f);
    }
}

static void rx_byte(uint8_t byte)
{
    switch (rx_state) {
    case RX_IDLE:
        if (byte == HALO_SYNC) {
            rx_crc = HALO_CRC_INIT;
            rx_have = 0;
            rx_state = RX_TYPE;
        }
        break;
    case RX_TYPE:
        rx.type = byte;
        rx_crc = halo_crc16_update(rx_crc, byte);
        rx_state = RX_LEN_LO;
        break;
    case RX_LEN_LO:
        rx.len = byte;
        rx_crc = halo_crc16_update(rx_crc, byte);
        rx_state = RX_LEN_HI;
        break;
    case RX_LEN_HI:
        rx.len |= (uint16_t)((uint16_t)byte << 8);
        rx_crc = halo_crc16_update(rx_crc, byte);
        if (rx.len > sizeof(rx.payload)) {
            rx_state = RX_IDLE;
        } else {
            rx_state = rx.len == 0u ? RX_CRC : RX_BODY;
        }
        break;
    case RX_BODY:
        rx.payload[rx_have++] = byte;
        rx_crc = halo_crc16_update(rx_crc, byte);
        if (rx_have >= rx.len) {
            rx_state = RX_CRC;
        }
        break;
    case RX_CRC:
        rx_crc = halo_crc16_update(rx_crc, byte);
        rx_state = RX_CRC_LO;
        break;
    default:
        rx_crc = halo_crc16_update(rx_crc, byte);
        rx_state = RX_IDLE;
        if (rx_crc == 0u) {
            (void)k_msgq_put(&rx_q, &rx, K_NO_WAIT);
        }
        break;
    }
}

static void halolink_isr(const struct device *dev, void *user_data)
{
    ARG_UNUSED(user_data);
    if (!uart_irq_update(dev)) {
        return;
    }
    if (tx_tail != tx_head) {
        while (tx_tail != tx_head && (*HALOLINK_SR & HALOLINK_SR_TXE) != 0u) {
            *HALOLINK_DR = tx_ring[tx_head];
            tx_head = (tx_head + 1u) % TX_RING_LEN;
        }
        if (tx_tail == tx_head) {
            uart_irq_tx_disable(link_uart);
            k_sem_give(&tx_space);
        }
    }
    if ((*HALOLINK_SR & HALOLINK_SR_RXNE) == 0u) {
        return;
    }
    do {
        uint8_t byte = (uint8_t)*HALOLINK_DR;

        rx_byte(byte);
    } while ((*HALOLINK_SR & HALOLINK_SR_RXNE) != 0u);
}

void uplink_init(void)
{
    k_sem_init(&tx_space, 0, 1);
    rx_state = RX_IDLE;
    rx_have = 0;
    rx_crc = HALO_CRC_INIT;
    cmd_count = 0;
    uart_irq_callback_user_data_set(link_uart, halolink_isr, NULL);
    uart_irq_rx_enable(link_uart);
}

uint16_t uplink_cmd_count(void)
{
    return cmd_count;
}

uint32_t uplink_backlog(void)
{
    return sci_backlog();
}