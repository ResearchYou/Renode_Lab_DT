/* PDU link (spec section 4) and the precharge state machine (TODO 3). */
#include <string.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "chain.h"
#include "pdu.h"
#include "link.h"

#define PDU_POLL_MS 1u
#define PDU_TIMEOUT_MS 20u
#define PDU_RETRIES 2u
#define PDU_ERROR_NO_ANSWER (-5)

static void pdu_raw_send(uint8_t cmd, const uint8_t *payload, size_t n)
{
    uint8_t f[CHAIN_MAX_FRAME];
    size_t len = frame_build(cmd, 0, payload, n, f);

    for (size_t i = 0; i < len; i++) {
        uart_poll_out(link_pdu_dev(), f[i]);
    }
}

void pdu_put_u16(uint8_t *out, uint16_t v)
{
    out[0] = (uint8_t)(v >> 8);
    out[1] = (uint8_t)v;
}

void pdu_put_i16(uint8_t *out, int16_t v)
{
    pdu_put_u16(out, (uint16_t)v);
}

uint16_t pdu_get_u16(const uint8_t *in)
{
    return (uint16_t)(((uint16_t)in[0] << 8) | in[1]);
}

int16_t pdu_get_i16(const uint8_t *in)
{
    return (int16_t)pdu_get_u16(in);
}

size_t pdu_send_contactors(uint8_t state)
{
    pdu_raw_send(PDU_CMD_CONTACTORS, &state, 1);
    return 7u;
}

size_t pdu_send_limits(uint16_t max_dis_da, uint16_t max_chg_da)
{
    uint8_t p[PDU_PAYLOAD_LIMITS];

    pdu_put_u16(&p[0], max_dis_da);
    pdu_put_u16(&p[2], max_chg_da);
    pdu_raw_send(PDU_CMD_LIMITS, p, sizeof(p));
    return 10u;
}

size_t pdu_send_status(const struct pdu_status *st)
{
    uint8_t p[PDU_PAYLOAD_STATUS];

    pdu_put_u16(&p[0], st->soc10);
    pdu_put_u16(&p[2], st->min_mv);
    pdu_put_u16(&p[4], st->max_mv);
    pdu_put_i16(&p[6], st->max_t_dc);
    p[8] = st->flags;
    pdu_raw_send(PDU_CMD_STATUS, p, sizeof(p));
    return 15u;
}

int pdu_transact(uint8_t cmd, const uint8_t *payload, size_t n, uint8_t retries,
                 struct chain_frame *rsp, uint8_t *rsp_buf, size_t rsp_buf_len)
{
    for (uint8_t attempt = 0; attempt <= retries; attempt++) {
        uint32_t deadline;

        pdu_raw_send(cmd, payload, n);
        deadline = (uint32_t)k_uptime_get() + PDU_TIMEOUT_MS;
        for (;;) {
            uint8_t buf[CHAIN_MAX_FRAME];
            size_t got = link_pdu_pop(buf, sizeof(buf));

            if (got > 0) {
                struct chain_frame fr;

                if (frame_parse(buf, got, &fr) == 0 && (fr.cmd & CHAIN_RSP_FLAG) != 0 &&
                    (fr.cmd & 0x3Fu) == cmd) {
                    if (rsp != NULL && rsp_buf != NULL && fr.payload_len <= rsp_buf_len) {
                        memcpy(rsp_buf, fr.payload, fr.payload_len);
                        rsp->cmd = fr.cmd;
                        rsp->addr = fr.addr;
                        rsp->payload = rsp_buf;
                        rsp->payload_len = fr.payload_len;
                    }
                    return 0;
                }
            }
            if ((int32_t)((uint32_t)k_uptime_get() - deadline) >= 0) {
                break;
            }
            k_sleep(K_MSEC(PDU_POLL_MS));
        }
    }
    return PDU_ERROR_NO_ANSWER;
}

int pdu_get_bus(struct pdu_bus *out)
{
    uint8_t buf[CHAIN_MAX_FRAME];
    struct chain_frame rsp;
    int err = pdu_transact(PDU_CMD_GET_BUS, NULL, 0, PDU_RETRIES, &rsp, buf, sizeof(buf));

    if (err != 0 || rsp.payload_len != PDU_RSP_GET_BUS_LEN) {
        return err != 0 ? err : CHAIN_ERR_LEN;
    }
    out->bus_10mv = pdu_get_u16(&rsp.payload[0]);
    out->current_da = pdu_get_i16(&rsp.payload[2]);
    return 0;
}

int pdu_contactors(uint8_t state, struct pdu_contactor_rsp *out)
{
    uint8_t buf[CHAIN_MAX_FRAME];
    struct chain_frame rsp;
    int err = pdu_transact(PDU_CMD_CONTACTORS, &state, 1, PDU_RETRIES, &rsp, buf, sizeof(buf));

    if (err != 0 || rsp.payload_len != PDU_RSP_CONTACTORS_LEN) {
        return err != 0 ? err : CHAIN_ERR_LEN;
    }
    if (out != NULL) {
        out->state = rsp.payload[0];
        out->bus_10mv = pdu_get_u16(&rsp.payload[1]);
    }
    return 0;
}