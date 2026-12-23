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

/* TODO 2: used once chain_transact sends a frame; the stub does not send yet. */
static void __attribute__((unused)) chain_raw_send(const uint8_t *f, size_t n)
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
    /* TODO 1: CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no reflection, no final xor) over
     * everything from len through the payload, sent high byte first (spec section 3).
     * The starter returns 0: implement the CRC and the frame helpers below. */
    (void)buf;
    (void)len;
    return 0u;
}

size_t frame_build(uint8_t cmd, uint8_t addr, const uint8_t *payload, size_t n, uint8_t *out)
{
    /* TODO 1: 0xA5 | len (cmd + addr + payload) | cmd | addr | payload | crc16 high byte first;
     * return n + CHAIN_OVERHEAD (spec section 3). */
    (void)cmd;
    (void)addr;
    (void)payload;
    (void)n;
    (void)out;
    return 0u;
}

int frame_parse(const uint8_t *buf, size_t len, struct chain_frame *f)
{
    /* TODO 1: check sync, length and CRC in this order: CHAIN_ERR_SYNC, CHAIN_ERR_SHORT,
     * CHAIN_ERR_LEN, CHAIN_ERR_CRC; fill f (payload points into buf) and return 0
     * (spec section 3). */
    (void)buf;
    (void)len;
    (void)f;
    return CHAIN_ERR_CRC;
}

size_t frame_build_error(uint8_t cmd, uint8_t addr, uint8_t code, uint8_t *out)
{
    /* TODO 1: an error answer 0xC0 | cmd with the one error byte as payload (spec section 3). */
    (void)cmd;
    (void)addr;
    (void)code;
    (void)out;
    return 0u;
}

int chain_rec_decode(const uint8_t *buf, size_t len, struct chain_record *r)
{
    /* TODO 1: decode a 15- or 19-byte big-endian record; return CHAIN_ERR_LEN for any other
     * length (spec sections 3 and 7). */
    (void)buf;
    (void)len;
    (void)r;
    return CHAIN_ERR_LEN;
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
/* TODO 2: used once chain_transact calls it; the stub returns a timeout first. */
static int __attribute__((unused)) chain_wait_answer(uint8_t cmd, uint8_t addr, uint8_t retries, struct chain_frame *rsp,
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
    /* TODO 2: build and send the frame, wait for the answer 0x80 | cmd (an error answer
     * 0xC0 | cmd is kept in the frame), timeout per hop count, up to `retries` extra
     * attempts. Use chain_wait_answer and frame_build above; on timeout return CHAIN_ERR_SHORT
     * (spec sections 3 and 7). The starter returns a timeout. */
    (void)cmd;
    (void)addr;
    (void)payload;
    (void)n;
    (void)retries;
    (void)rsp;
    (void)rsp_buf;
    (void)rsp_buf_len;
    return CHAIN_ERR_SHORT;
}

uint8_t chain_auto_address(void)
{
    /* TODO 2: AUTO_ADDRESS starting at address 1; return the module count the last CMU
     * reports (0 on timeout or error) (spec sections 3 and 7). The starter returns 0. */
    return 0u;
}

#ifndef CHAIN_HOST_TEST
void chain_send_raw(uint8_t cmd, uint8_t addr, const uint8_t *payload, size_t n)
{
    uint8_t f[CHAIN_MAX_FRAME];
    size_t len = frame_build(cmd, addr, payload, n, f);

    chain_raw_send(f, len);
}
#endif