/* Test BMU: the organiser's chain master and PDU driver. It carries the whole scenario.
 *
 * Chain (USART3): PING 1..4 from 0.3 s every 50 ms, AUTO_ADDRESS at 0.5 s, then from 1.0 s
 * every 100 ms a SNAPSHOT and 2 ms later a READ_ALL. READ_ONE 2 at 5.0 s, SET_BALANCE module 4
 * mask 0x1 for 25 (units of 0.1 pack minute) at 13.5 s.
 *
 * PDU (USART1, n5): from 0.5 s every 100 ms LIMITS 600 / 120 (60 A / 12 A), every 100 ms STATUS,
 * every 10 ms GET_BUS. CONTACTORS 1 at 0.6 s; F6 makes that first precharge fail (the bus stays
 * at 0 V), so the script sends CONTACTORS 0 at 1.0 s, CONTACTORS 1 at 1.2 s, and CONTACTORS 2
 * once GET_BUS shows the bus at >= 90 % of the pack voltage. The script runs to 41 s (the whole
 * plan); the test BMU is not the reference: it never PINGs after 0.5-0.7 s, never reacts to F4,
 * so `comms-loss` FAILs on its logs. It does not check CRCs either, but its next 100 ms
 * READ_ALL counts as the F5 re-read, and its fixed 60 A / 12 A limits never change on the F5
 * record (wrong CRC and cell 1 reading 2500 mV), so `bad-record` PASSes.
 *
 * The chain and PDU run on their own UARTs and the log on printk, so every line is just a line:
 * the BMU writes one line per decoded record and check_smoke.py decodes the frames from the
 * CMU and PDU logs. Upon a SNAPSHOT every CMU latches and holds that latch, and each READ_ALL
 * then carries one record per CMU, so a late READ_ALL still reports the latch its SNAPSHOT took.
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
#define END_MS 40900
#define FRAME_GAP_US 1000
/* A GET_BUS answer takes a few hundred microseconds; this only bounds the buffer wait. */
#define PDU_RX_WAIT_US 100

#define PDU_FROM_MS 500
#define PDU_EVERY_MS 100
#define PDU_GET_BUS_MS 20
#define PDU_CONTACTORS_1_MS 600
#define PDU_F6_WAIT_MS 400
#define PDU_F6_GAP_MS 200
#define PDU_DIS_DA 600u
#define PDU_CHG_DA 120u
#define PDU_STATUS_SOC10 712u
#define PDU_STATUS_MIN_MV 3400u
#define PDU_STATUS_MAX_MV 3900u
#define PDU_STATUS_T_DC 253
#define PDU_STATUS_FLAGS 0u
/* F6: the retry 200 ms after the all-open closes the precharge relay; after that the bus has
 * to reach 90 % of the pack before the script closes the mains. */
#define PDU_RETRY_MS 200
#define PDU_INRUSH_NUM 9u
#define PDU_INRUSH_DEN 10u

#define PDU_CMD_CONTACTORS 0x10u
#define PDU_CMD_LIMITS 0x11u
#define PDU_CMD_STATUS 0x12u
#define PDU_CMD_GET_BUS 0x13u
#define PDU_STATE_OFF 0u
#define PDU_STATE_PRECHARGE 1u
#define PDU_STATE_RUN 2u
#define PDU_STATE_RUN_PRECHARGE_OPEN 3u

struct rxrec {
    uint8_t n;
    uint8_t d[CHAIN_MAX_FRAME];
};

K_MSGQ_DEFINE(rxq, sizeof(struct rxrec), 32, 4);
K_MSGQ_DEFINE(pdurxq, sizeof(struct rxrec), 16, 4);

static const struct device *const chain_dev = DEVICE_DT_GET(DT_NODELABEL(usart3));
static const struct device *const pdu_dev = DEVICE_DT_GET(DT_NODELABEL(usart1));
static uint32_t rx_last_us;
static size_t rx_got;
static uint8_t rx_buf[CHAIN_MAX_FRAME];
static uint32_t pdu_rx_last_us;
static uint32_t pdu_rx_first_us;
static volatile uint32_t pdu_rx_frames;
static size_t pdu_rx_got;
static uint8_t pdu_rx_buf[CHAIN_MAX_FRAME];
/* The PDU's last GET_BUS answer and the pack voltage from the last CMU 1 record. */
static uint16_t bus_10mv;
static uint16_t pack_10mv;
static bool pdu_contactors_1_sent;
static bool pdu_contactors_0_sent;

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

static void send_pdu(uint8_t cmd, const uint8_t *p, size_t n)
{
    uint8_t f[CHAIN_MAX_FRAME];
    size_t len = chain_frame_build(cmd, 0, p, n, f);

    for (size_t i = 0; i < len; i++) {
        uart_poll_out(pdu_dev, f[i]);
    }
}

static void log_record(const struct chain_record *r)
{
    if (r->addr == 1) {
        pack_10mv = r->pack_10mv;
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

static void pdu_answer(const uint8_t *f, size_t len)
{
    struct chain_frame fr;

    if (chain_frame_parse(f, len, &fr) != 0 || (fr.cmd & 0x80u) == 0) {
        return;
    }
    switch (fr.cmd & 0x7Fu) {
    case PDU_CMD_GET_BUS:
        if (fr.payload_len == 4) {
            bus_10mv = (uint16_t)(((uint16_t)fr.payload[0] << 8) | fr.payload[1]);
            printk("PDU BUS bus=%u cur=%d\n", bus_10mv,
                   (int)(int16_t)(((uint16_t)fr.payload[2] << 8) | fr.payload[3]));
        }
        break;
    case PDU_CMD_CONTACTORS:
        if (fr.payload_len == 3) {
            printk("PDU CONT state=%u bus=%u\n", fr.payload[0],
                   (unsigned)(((uint16_t)fr.payload[1] << 8) | fr.payload[2]));
        }
        break;
    case PDU_CMD_STATUS:
        if (fr.payload_len == 2) {
            printk("PDU DEMAND da=%d\n", (int)(int16_t)(((uint16_t)fr.payload[0] << 8) | fr.payload[1]));
        }
        break;
    default:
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

static void pdu_rx_thread(void *a, void *b, void *c)
{
    struct rxrec r;

    ARG_UNUSED(a);
    ARG_UNUSED(b);
    ARG_UNUSED(c);
    while (true) {
        k_msgq_get(&pdurxq, &r, K_FOREVER);
        pdu_answer(r.d, r.n);
    }
}

K_THREAD_DEFINE(rx_id, 1024, rx_thread, NULL, NULL, NULL, 8, 0, 0);
K_THREAD_DEFINE(pdu_rx_id, 1024, pdu_rx_thread, NULL, NULL, NULL, 8, 0, 0);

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

static void pdu_rx_byte(uint8_t b)
{
    uint32_t t = now_us();
    size_t got = pdu_rx_got;

    if (got == 0) {
        pdu_rx_first_us = t;
    }

    if (got != 0 && (t - pdu_rx_last_us > FRAME_GAP_US || got >= CHAIN_MAX_FRAME)) {
        got = 0;
    }
    pdu_rx_last_us = t;
    pdu_rx_buf[got++] = b;
    pdu_rx_got = got;
    if (got <= CHAIN_MIN_LEN || chain_frame_parse(pdu_rx_buf, got, NULL) != 0) {
        return;
    }
    pdu_rx_got = 0;
    pdu_rx_frames++;
    struct rxrec r = {.n = (uint8_t)got};

    memcpy(r.d, pdu_rx_buf, got);
    k_msgq_put(&pdurxq, &r, K_NO_WAIT);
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

static void pdu_isr(const struct device *dev, void *user)
{
    uint8_t b;

    ARG_UNUSED(user);
    while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
        if (uart_fifo_read(dev, &b, 1) != 1) {
            break;
        }
        pdu_rx_byte(b);
    }
}

static bool bus_at_90pct(void)
{
    return pack_10mv != 0 && bus_10mv * PDU_INRUSH_DEN >= pack_10mv * PDU_INRUSH_NUM;
}

/* The PDU side of the fixed script, on its own 1 ms timer: the chain loop sleeps through the
 * 2 ms READ_ALL delay and would make the GET_BUS grid drift. Every frame is paced by the
 * uptime so nothing drifts. */
static void pdu_step(void);

static void pdu_timer_expiry(struct k_timer *timer)
{
    ARG_UNUSED(timer);
    pdu_step();
}

K_TIMER_DEFINE(pdu_timer, pdu_timer_expiry, NULL);

static void pdu_step(void)
{
    static uint32_t last_100_ms;
    static uint32_t last_bus_ms;
    static uint32_t contactors_1_ms;
    static uint32_t contactors_0_ms;
    static uint8_t next_pdu_state = PDU_STATE_PRECHARGE;
    uint32_t now_ms = (uint32_t)k_uptime_get();
    const uint8_t limits[4] = {(uint8_t)(PDU_DIS_DA >> 8), (uint8_t)PDU_DIS_DA,
                               (uint8_t)(PDU_CHG_DA >> 8), (uint8_t)PDU_CHG_DA};
    const uint8_t status[9] = {(uint8_t)(PDU_STATUS_SOC10 >> 8), (uint8_t)PDU_STATUS_SOC10,
                               (uint8_t)(PDU_STATUS_MIN_MV >> 8), (uint8_t)PDU_STATUS_MIN_MV,
                               (uint8_t)(PDU_STATUS_MAX_MV >> 8), (uint8_t)PDU_STATUS_MAX_MV,
                               (uint8_t)((uint16_t)PDU_STATUS_T_DC >> 8),
                               (uint8_t)PDU_STATUS_T_DC, PDU_STATUS_FLAGS};

    if (now_ms < PDU_FROM_MS) {
        return;
    }
    
    
    if (now_ms - last_100_ms >= PDU_EVERY_MS) {
        last_100_ms = now_ms;
        send_pdu(PDU_CMD_LIMITS, limits, sizeof(limits));
        send_pdu(PDU_CMD_STATUS, status, sizeof(status));
    }
    if (now_ms - last_bus_ms >= PDU_GET_BUS_MS) {
        /* one frame at a time on the PDU link: the reply is read before the next request */
        last_bus_ms = now_ms;
        send_pdu(PDU_CMD_GET_BUS, NULL, 0);
        k_busy_wait(PDU_RX_WAIT_US);
        printk("PDU DBG b=%u\n", (unsigned)bus_10mv);
    }
    if (next_pdu_state == PDU_STATE_PRECHARGE && !pdu_contactors_1_sent) {
        if (now_ms < PDU_CONTACTORS_1_MS) {
            return;
        }
        /* CONTACTORS 1 at 0.6 s */
        pdu_contactors_1_sent = true;
        contactors_1_ms = now_ms;
        send_pdu(PDU_CMD_CONTACTORS, &next_pdu_state, 1);
        next_pdu_state = PDU_STATE_OFF;
        return;
    }
    /* F6: the first precharge fails; wait 400 ms, open all, retry 200 ms later. */
    if (next_pdu_state == PDU_STATE_OFF && pdu_contactors_1_sent && !pdu_contactors_0_sent &&
        now_ms - contactors_1_ms >= PDU_F6_WAIT_MS) {
        pdu_contactors_0_sent = true;
        contactors_0_ms = now_ms;
        send_pdu(PDU_CMD_CONTACTORS, &next_pdu_state, 1);
        next_pdu_state = PDU_STATE_PRECHARGE;
        return;
    }
    if (next_pdu_state == PDU_STATE_PRECHARGE && pdu_contactors_0_sent &&
        now_ms - contactors_0_ms >= PDU_F6_GAP_MS) {
        const uint8_t state = PDU_STATE_PRECHARGE;

        next_pdu_state = PDU_STATE_RUN; /* 1 again; the mains wait for the bus */
        send_pdu(PDU_CMD_CONTACTORS, &state, 1);
        return;
    }
    if (next_pdu_state == PDU_STATE_RUN && pdu_contactors_0_sent &&
        now_ms - contactors_0_ms >= PDU_F6_GAP_MS + PDU_RETRY_MS && bus_at_90pct()) {
        const uint8_t state = PDU_STATE_RUN;

        next_pdu_state = PDU_STATE_RUN_PRECHARGE_OPEN;
        send_pdu(PDU_CMD_CONTACTORS, &state, 1);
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
    if (!device_is_ready(pdu_dev) || uart_configure(pdu_dev, &cfg) != 0) {
        printk("C NOFORMAT PDU\n");
        return 0;
    }
    uart_irq_callback_user_data_set(chain_dev, isr, NULL);
    uart_irq_rx_enable(chain_dev);
    uart_irq_callback_user_data_set(pdu_dev, pdu_isr, NULL);
    uart_irq_rx_enable(pdu_dev);
    k_timer_start(&pdu_timer, K_MSEC(1), K_MSEC(1));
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
    while (k_uptime_get_32() < SNAP_FROM_MS) {
        k_sleep(K_MSEC(1));
    }

    /* Every 100 ms until the smoke ends: SNAPSHOT, then READ_ALL 2 ms later; at 5.0 s a READ_ONE
     * goes out next to the SNAPSHOT, at 13.5 s the SET_BALANCE. The PDU link runs on its own
     * 1 ms timer (pdu_step). */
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
        /* The next SNAPSHOT waits for the 100 ms grid, not 100 ms after the last one. */
        at_ms += SNAP_EVERY_MS;
        while (k_uptime_get_32() < at_ms) {
            k_sleep(K_MSEC(1));
        }
    }
    while (true) {
        k_sleep(K_SECONDS(1));
    }
    return 0;
}