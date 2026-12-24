/* VoltChain PDU link protocol (spec section 4).
 *
 * Same framing and CRC as the chain, point to point; addr is always 0.
 * The PDU opens all contactors if it receives no LIMITS frame for 500 ms (watchdog) and never
 * closes a main contactor while the bus is below 90 % of the pack (INRUSH_BLOCKED).
 */
#ifndef PDU_H
#define PDU_H

#include <stddef.h>
#include <stdint.h>

#define PDU_CMD_CONTACTORS 0x10u /* state: 0 off, 1 precharge, 2 run, 3 run + precharge open */
#define PDU_CMD_LIMITS 0x11u     /* uint16 max discharge (0.1 A), uint16 max charge (0.1 A) */
#define PDU_CMD_STATUS 0x12u     /* soc10, min mV, max mV, max temp 0.1 degC, flags */
#define PDU_CMD_GET_BUS 0x13u    /* no payload */

#define PDU_RSP_CONTACTORS 0x90u /* state reached, bus voltage (10 mV) */
#define PDU_RSP_LIMITS 0x91u     /* echo */
#define PDU_RSP_STATUS 0x92u     /* demand the vehicle wants now (int16 0.1 A) */
#define PDU_RSP_GET_BUS 0x93u    /* bus voltage (10 mV), present pack current (0.1 A) */

#define PDU_STATE_OFF 0u
#define PDU_STATE_PRECHARGE 1u
#define PDU_STATE_RUN 2u
#define PDU_STATE_RUN_PRECHARGE_OPEN 3u

#define PDU_PAYLOAD_CONTACTORS 1u
#define PDU_PAYLOAD_LIMITS 4u
#define PDU_PAYLOAD_STATUS 9u
#define PDU_RSP_CONTACTORS_LEN 3u
#define PDU_RSP_GET_BUS_LEN 4u
#define PDU_RSP_STATUS_LEN 2u

struct pdu_status {
    uint16_t soc10; /* percent x10 */
    uint16_t min_mv;
    uint16_t max_mv;
    int16_t max_t_dc; /* 0.1 degC */
    uint8_t flags;
};

struct pdu_contactor_rsp {
    uint8_t state;
    uint16_t bus_10mv;
};

struct pdu_bus {
    uint16_t bus_10mv;
    int16_t current_da;
};

/* Put helpers (big-endian). */
void pdu_put_u16(uint8_t *out, uint16_t v);
void pdu_put_i16(uint8_t *out, int16_t v);
uint16_t pdu_get_u16(const uint8_t *in);
int16_t pdu_get_i16(const uint8_t *in);

/* Send the commands. Return the frame length sent. */
size_t pdu_send_contactors(uint8_t state);
size_t pdu_send_limits(uint16_t max_dis_da, uint16_t max_chg_da);
size_t pdu_send_status(const struct pdu_status *st);

/* Request/answer helpers. Return 0 or a negative error (CHAIN_ERR_*, or -5 no answer). */
int pdu_transact(uint8_t cmd, const uint8_t *payload, size_t n, uint8_t retries,
                 struct chain_frame *rsp, uint8_t *rsp_buf, size_t rsp_buf_len);
int pdu_get_bus(struct pdu_bus *out);
int pdu_contactors(uint8_t state, struct pdu_contactor_rsp *out);

#endif