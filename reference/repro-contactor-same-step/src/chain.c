/* Chain framing (TODO 1) and the chain master (TODO 2).
 *
 * Everything in this file is pure C11 and is linked into the host gate; the Zephyr-specific
 * links (chain_send_frames, chain_poll_frame) are at the bottom and are compiled out for the
 * host gate with -DCHAIN_HOST_TEST. The per-hop forwarding time of the CMUs is 200 us and the
 * Renode UART quantum is 100 us, so one hop costs about a millisecond.
 */
#include <string.h>

#include "chain.h"

#ifndef CHAIN_HOST_TEST
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include "link.h"
#endif

/* Thin platform seam: the test harness replaces these with fakes; the app uses the UART. */
#ifndef CHAIN_HOST_TEST

static uint32_t chain_now_ms(void)
{
    return (uint32_t)k_uptime_get();
}

static void chain_delay_ms(uint32_t ms)
{
    k_sleep(K_MSEC(ms));
}

static void chain_raw_send(const uint8_t *f, size_t n)
{
    for (size_t i = 0; i < n; i++) {
        uart_poll_out(link_chain_dev(), f[i]);
    }
}

/* Drain one frame from the chain RX ring; returns its length or 0. */
static size_t chain_raw_recv(uint8_t *buf, size_t cap)
{
    return link_chain_pop(buf, cap);
}

#else

extern uint32_t chain_test_now_ms(void);
extern void chain_test_delay_ms(uint32_t ms);
extern void chain_test_send(const uint8_t *f, size_t n);
extern size_t chain_test_recv(uint8_t *buf, size_t cap);

static uint32_t chain_now_ms(void)
{
    return chain_test_now_ms();
}

static void chain_delay_ms(uint32_t ms)
{
    chain_test_delay_ms(ms);
}

static void chain_raw_send(const uint8_t *f, size_t n)
{
    chain_test_send(f, n);
}

static size_t chain_raw_recv(uint8_t *buf, size_t cap)
{
    return chain_test_recv(buf, cap);
}

#endif

/* ---- TODO 1: CRC and frames ------------------------------------------------------------ */

uint16_t crc16_ccitt(const uint8_t *buf, size_t len)
{
    static const uint16_t tab[16] = {0x0000, 0x1021, 0x2042, 0x3063, 0x4084, 0x50A5, 0x60C6,
                                     0x70E7, 0x8108, 0x9129, 0xA14A, 0xB16B, 0xC18C, 0xD1AD,
                                     0xE1CE, 0xF1EF};
    uint16_t crc = CHAIN_CRC_INIT;

    for (size_t i = 0; i < len; i++) {
        crc = (uint16_t)((crc << 4) ^ tab[((crc >> 12) ^ (buf[i] >> 4)) & 0x0Fu]);
        crc = (uint16_t)((crc << 4) ^ tab[((crc >> 12) ^ buf[i]) & 0x0Fu]);
    }
    return crc;
}

size_t frame_build(uint8_t cmd, uint8_t addr, const uint8_t *payload, size_t n, uint8_t *out)
{
    size_t pos = 0;

    out[pos++] = CHAIN_SYNC;
    out[pos++] = (uint8_t)(n + CHAIN_MIN_LEN);
    out[pos++] = cmd;
    out[pos++] = addr;
    for (size_t i = 0; i < n; i++) {
        out[pos++] = payload[i];
    }
    /* The CRC covers len through the payload (everything but the sync byte), high byte first. */
    uint16_t crc = crc16_ccitt(&out[1], pos - 1u);

    out[pos++] = (uint8_t)(crc >> 8);
    out[pos++] = (uint8_t)crc;
    return pos;
}

int frame_parse(const uint8_t *buf, size_t len, struct chain_frame *f)
{
    if (len < 1u || buf[0] != CHAIN_SYNC) {
        return CHAIN_ERR_SYNC;
    }
    if (len < 2u) {
        return CHAIN_ERR_SHORT;
    }
    size_t body = (size_t)buf[1];

    if (body < CHAIN_MIN_LEN || body > CHAIN_MIN_LEN + CHAIN_MAX_PAYLOAD) {
        return CHAIN_ERR_LEN;
    }
    size_t total = body + 4u; /* sync, len, cmd/addr/payload and two CRC bytes */

    if (len < total) {
        return CHAIN_ERR_SHORT;
    }
    if (len != total) {
        return CHAIN_ERR_CRC; /* a stray trailing byte */
    }
    uint16_t crc = crc16_ccitt(&buf[1], body + 1u);
    uint16_t got = (uint16_t)(((uint16_t)buf[body + 2u] << 8) | buf[body + 3u]);

    if (got != crc) {
        return CHAIN_ERR_CRC;
    }
    if (f != NULL) {
        f->cmd = buf[2];
        f->addr = buf[3];
        f->payload = &buf[4];
        f->payload_len = body - CHAIN_MIN_LEN;
    }
    return 0;
}

size_t frame_build_error(uint8_t cmd, uint8_t addr, uint8_t code, uint8_t *out)
{
    return frame_build((uint8_t)(CHAIN_ERR_FLAG | cmd), addr, &code, 1, out);
}

int chain_rec_decode(const uint8_t *buf, size_t len, struct chain_record *r)
{
    if (len == CHAIN_RECORD_LEN) {
        r->pack_da = 0;
        r->pack_10mv = 0;
    } else if (len == CHAIN_RECORD_SHUNT_LEN) {
        r->pack_da = (int16_t)(((uint16_t)buf[15] << 8) | buf[16]);
        r->pack_10mv = (uint16_t)(((uint16_t)buf[17] << 8) | buf[18]);
    } else {
        return CHAIN_ERR_LEN;
    }
    r->addr = buf[0];
    r->seq = buf[1];
    for (int i = 0; i < 4; i++) {
        r->mv[i] = (uint16_t)(((uint16_t)buf[2 + 2 * i] << 8) | buf[3 + 2 * i]);
    }
    for (int i = 0; i < 2; i++) {
        r->ddegc[i] = (int16_t)(((uint16_t)buf[10 + 2 * i] << 8) | buf[11 + 2 * i]);
    }
    r->status = buf[14];
    return 0;
}

/* ---- TODO 2: chain master -------------------------------------------------------------- */

/* One hop through a CMU costs a few hundred microseconds of forwarding plus the 100 us UART
 * quantum; the per-hop timeout is generous so a full chain of four answers within ~12 ms. */
#define CHAIN_HOP_MS 5u
#define CHAIN_BASE_MS 3u
#define CHAIN_POLL_MS 1u
#define CHAIN_ADDR_RETRIES 2u
#define CHAIN_TXN_RETRIES 2u

static uint32_t chain_timeout_ms(uint8_t addr)
{
    return CHAIN_BASE_MS + CHAIN_HOP_MS * (addr == 0 ? CHAIN_MODULES : addr);
}

/* Wait for one frame with cmd 0x80 | cmd and addr matching (any error frame also matches). */
static int chain_wait_answer(uint8_t cmd, uint8_t addr, uint8_t retries, struct chain_frame *rsp,
                             uint8_t *rsp_buf, size_t rsp_buf_len)
{
    uint32_t deadline = chain_now_ms() + chain_timeout_ms(addr) * (retries + 1u);

    for (;;) {
        uint8_t buf[CHAIN_MAX_FRAME];
        size_t n = chain_raw_recv(buf, sizeof(buf));

        if (n > 0) {
            struct chain_frame fr;

            if (frame_parse(buf, n, &fr) == 0 && (fr.cmd & CHAIN_RSP_FLAG) != 0 &&
                (fr.cmd & 0x3Fu) == cmd) {
                /* An error answer (0xC0 | cmd) is passed back to the caller as-is. */
                if (rsp != NULL && rsp_buf != NULL && fr.payload_len <= rsp_buf_len) {
                    memcpy(rsp_buf, fr.payload, fr.payload_len);
                    rsp->cmd = fr.cmd;
                    rsp->addr = fr.addr;
                    rsp->payload = rsp_buf;
                    rsp->payload_len = fr.payload_len;
                } else if (rsp != NULL) {
                    rsp->cmd = fr.cmd;
                    rsp->addr = fr.addr;
                    rsp->payload = NULL;
                    rsp->payload_len = fr.payload_len;
                }
                return 0;
            }
        }
        if ((int32_t)(chain_now_ms() - deadline) >= 0) {
            return CHAIN_ERR_SHORT;
        }
        chain_delay_ms(CHAIN_POLL_MS);
    }
}

int chain_transact(uint8_t cmd, uint8_t addr, const uint8_t *payload, size_t n, uint8_t retries,
                   struct chain_frame *rsp, uint8_t *rsp_buf, size_t rsp_buf_len)
{
    uint8_t f[CHAIN_MAX_FRAME];

    if (n > CHAIN_MAX_PAYLOAD) {
        return CHAIN_ERR_LEN;
    }
    if (retries > CHAIN_TXN_RETRIES) {
        retries = CHAIN_TXN_RETRIES;
    }
    for (uint8_t attempt = 0; attempt <= retries; attempt++) {
        size_t len = frame_build(cmd, addr, payload, n, f);
        int err;

        chain_raw_send(f, len);
        err = chain_wait_answer(cmd, addr, 0, rsp, rsp_buf, rsp_buf_len);
        if (err == 0) {
            return 0;
        }
    }
    return CHAIN_ERR_SHORT;
}

uint8_t chain_auto_address(void)
{
    uint8_t next = 1;
    uint8_t rsp_buf[CHAIN_MAX_PAYLOAD];
    struct chain_frame rsp;
    int err;

    err = chain_transact(CHAIN_CMD_AUTO_ADDRESS, 0, &next, 1, CHAIN_ADDR_RETRIES, &rsp, rsp_buf,
                         sizeof(rsp_buf));
    if (err != 0 || rsp.payload_len != 1) {
        return 0;
    }
    return rsp.payload[0];
}

#ifndef CHAIN_HOST_TEST
void chain_send_raw(uint8_t cmd, uint8_t addr, const uint8_t *payload, size_t n)
{
    uint8_t f[CHAIN_MAX_FRAME];
    size_t len = frame_build(cmd, addr, payload, n, f);

    chain_raw_send(f, len);
}
#endif