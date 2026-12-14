#include "mb_slave.h"

#include <string.h>

#include "mb_crc.h"

#define FC_READ_COILS 0x01u
#define FC_READ_HOLDING 0x03u
#define FC_READ_INPUT 0x04u
#define FC_WRITE_COIL 0x05u
#define FC_WRITE_HOLDING 0x06u
#define FC_WRITE_MULTIPLE 0x10u

#define FIXED_REQ_LEN 8u /* unit fc addr(2) qty-or-value(2) crc(2) */
#define MULTI_HDR_LEN 9u /* unit fc start(2) qty(2) byte count, crc(2) */
#define MULTI_MAX_REGS 123u
#define READ_COILS_MAX 2000u
#define READ_REGS_MAX 125u
#define BROADCAST 0u
#define COIL_ON 0xFF00u
#define COIL_OFF 0x0000u

static uint16_t rd_u16(const uint8_t *p)
{
    return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

static void wr_u16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)(v >> 8);
    p[1] = (uint8_t)(v & 0xFFu);
}

static bool crc_ok(const uint8_t *frame, size_t len)
{
    uint16_t crc = mb_crc16(frame, len - 2u);

    return frame[len - 2u] == (uint8_t)(crc & 0xFFu) && frame[len - 1u] == (uint8_t)(crc >> 8);
}

static size_t add_crc(uint8_t *resp, size_t len)
{
    uint16_t crc = mb_crc16(resp, len);

    resp[len] = (uint8_t)(crc & 0xFFu);
    resp[len + 1u] = (uint8_t)(crc >> 8);
    return len + 2u;
}

size_t mb_exception(uint8_t unit, uint8_t fc, enum mb_exc exc, uint8_t *resp)
{
    resp[0] = unit;
    resp[1] = (uint8_t)(fc | 0x80u);
    resp[2] = (uint8_t)exc;
    return add_crc(resp, 3u);
}

/* In 32 bits, so start + qty cannot wrap. */
static bool range_ok(uint16_t start, uint16_t qty, uint16_t n)
{
    return (uint32_t)start + (uint32_t)qty <= (uint32_t)n;
}

/* A function code the register set has no table or callback for is an illegal function. */
static bool supported(const struct mb_regs *regs, uint8_t fc)
{
    switch (fc) {
    case FC_READ_COILS:
        return regs->n_coils > 0u && regs->read_coil != NULL;
    case FC_READ_HOLDING:
        return regs->n_holding > 0u && regs->read_holding != NULL;
    case FC_READ_INPUT:
        return regs->n_input > 0u && regs->read_input != NULL;
    case FC_WRITE_COIL:
        return regs->n_coils > 0u && regs->write_coil != NULL;
    case FC_WRITE_HOLDING:
    case FC_WRITE_MULTIPLE:
        return regs->n_holding > 0u && regs->write_holding != NULL;
    default:
        return false;
    }
}

/* Reads fill resp[3..] and return the byte count in *n. */
static enum mb_exc do_read(const struct mb_regs *regs, uint8_t fc, const uint8_t *req, size_t len, uint8_t *resp,
                           size_t *n)
{
    if (len != FIXED_REQ_LEN) {
        return MB_EX_ILLEGAL_VALUE;
    }
    uint16_t start = rd_u16(&req[2]);
    uint16_t qty = rd_u16(&req[4]);

    if (fc == FC_READ_COILS) {
        if (qty < 1u || qty > READ_COILS_MAX) {
            return MB_EX_ILLEGAL_VALUE;
        }
        if (!range_ok(start, qty, regs->n_coils)) {
            return MB_EX_ILLEGAL_ADDRESS;
        }
        *n = ((size_t)qty + 7u) / 8u;
        memset(&resp[3], 0, *n);
        for (uint16_t i = 0; i < qty; i++) {
            bool val = false;
            enum mb_exc exc = regs->read_coil(regs->ctx, (uint16_t)(start + i), &val);

            if (exc != MB_EX_NONE) {
                return exc;
            }
            if (val) {
                resp[3u + i / 8u] |= (uint8_t)(1u << (i % 8u));
            }
        }
        return MB_EX_NONE;
    }

    if (qty < 1u || qty > READ_REGS_MAX) {
        return MB_EX_ILLEGAL_VALUE;
    }
    uint16_t table = fc == FC_READ_INPUT ? regs->n_input : regs->n_holding;
    if (!range_ok(start, qty, table)) {
        return MB_EX_ILLEGAL_ADDRESS;
    }
    *n = (size_t)qty * 2u;
    for (uint16_t i = 0; i < qty; i++) {
        uint16_t val = 0;
        enum mb_exc exc = fc == FC_READ_INPUT ? regs->read_input(regs->ctx, (uint16_t)(start + i), &val)
                                              : regs->read_holding(regs->ctx, (uint16_t)(start + i), &val);

        if (exc != MB_EX_NONE) {
            return exc;
        }
        wr_u16(&resp[3u + 2u * i], val);
    }
    return MB_EX_NONE;
}

/* Writes; on success *n is the response length before the CRC. */
static enum mb_exc do_write(const struct mb_regs *regs, uint8_t fc, const uint8_t *req, size_t len, uint8_t *resp,
                            size_t *n)
{
    if (fc == FC_WRITE_COIL || fc == FC_WRITE_HOLDING) {
        if (len != FIXED_REQ_LEN) {
            return MB_EX_ILLEGAL_VALUE;
        }
        uint16_t addr = rd_u16(&req[2]);
        uint16_t val = rd_u16(&req[4]);
        enum mb_exc exc;

        if (fc == FC_WRITE_COIL) {
            if (val != COIL_ON && val != COIL_OFF) {
                return MB_EX_ILLEGAL_VALUE;
            }
            if (!range_ok(addr, 1u, regs->n_coils)) {
                return MB_EX_ILLEGAL_ADDRESS;
            }
            exc = regs->write_coil(regs->ctx, addr, val == COIL_ON);
        } else {
            if (!range_ok(addr, 1u, regs->n_holding)) {
                return MB_EX_ILLEGAL_ADDRESS;
            }
            exc = regs->write_holding(regs->ctx, addr, val);
        }
        if (exc == MB_EX_NONE) {
            memcpy(resp, req, 6u); /* the response echoes the request */
            *n = 6u;
        }
        return exc;
    }

    /* FC 0x10, holding registers only. */
    if (len < MULTI_HDR_LEN) {
        return MB_EX_ILLEGAL_VALUE;
    }
    uint16_t start = rd_u16(&req[2]);
    uint16_t qty = rd_u16(&req[4]);
    uint8_t byte_count = req[6];

    if (qty < 1u || qty > MULTI_MAX_REGS || byte_count != 2u * qty || len != MULTI_HDR_LEN + (size_t)byte_count) {
        return MB_EX_ILLEGAL_VALUE;
    }
    if (!range_ok(start, qty, regs->n_holding)) {
        return MB_EX_ILLEGAL_ADDRESS;
    }
    for (uint16_t i = 0; i < qty; i++) {
        enum mb_exc exc = regs->write_holding(regs->ctx, (uint16_t)(start + i), rd_u16(&req[7u + 2u * i]));

        if (exc != MB_EX_NONE) {
            return exc;
        }
    }
    memcpy(resp, req, 6u); /* unit fc start qty */
    *n = 6u;
    return MB_EX_NONE;
}

enum mb_result mb_slave_handle(uint8_t unit, const struct mb_regs *regs, const uint8_t *req, size_t len,
                               uint8_t *resp, size_t *resp_len, uint8_t *fc_out, enum mb_exc *exc_out)
{
    *resp_len = 0;
    if (fc_out != NULL) {
        *fc_out = 0;
    }
    if (exc_out != NULL) {
        *exc_out = MB_EX_NONE;
    }
    if (len < 4u) {
        return MB_IGNORE_SHORT;
    }
    if (!crc_ok(req, len)) {
        return MB_IGNORE_CRC;
    }
    if (req[0] != unit && req[0] != BROADCAST) {
        return MB_IGNORE_OTHER_UNIT;
    }

    bool broadcast = req[0] == BROADCAST;
    uint8_t fc = req[1];
    bool is_read = fc == FC_READ_COILS || fc == FC_READ_HOLDING || fc == FC_READ_INPUT;
    enum mb_exc exc;
    size_t n = 0;

    if (fc_out != NULL) {
        *fc_out = fc;
    }
    if (broadcast && is_read) {
        return MB_BROADCAST_DONE;
    }
    if (!supported(regs, fc)) {
        exc = MB_EX_ILLEGAL_FUNCTION;
    } else if (is_read) {
        exc = do_read(regs, fc, req, len, resp, &n);
    } else {
        exc = do_write(regs, fc, req, len, resp, &n);
    }
    if (exc_out != NULL) {
        *exc_out = exc;
    }
    if (broadcast) {
        return MB_BROADCAST_DONE;
    }
    if (exc != MB_EX_NONE) {
        *resp_len = mb_exception(unit, fc, exc, resp);
        return MB_RESPOND_EXCEPTION;
    }
    resp[0] = unit;
    resp[1] = fc;
    if (is_read) {
        resp[2] = (uint8_t)n;
        n += 3u;
    }
    *resp_len = add_crc(resp, n);
    return MB_RESPOND;
}

bool mb_sniff_write(const uint8_t *frame, size_t len, struct mb_write_event *ev)
{
    if (len < FIXED_REQ_LEN || !crc_ok(frame, len)) {
        return false;
    }
    uint8_t fc = frame[1];

    if (fc == FC_WRITE_COIL || fc == FC_WRITE_HOLDING) {
        if (len != FIXED_REQ_LEN) {
            return false;
        }
        ev->unit = frame[0];
        ev->fc = fc;
        ev->addr = rd_u16(&frame[2]);
        ev->count = 1u;
        ev->values[0] = rd_u16(&frame[4]);
        return true;
    }
    if (fc != FC_WRITE_MULTIPLE || len < MULTI_HDR_LEN) {
        return false;
    }
    uint16_t qty = rd_u16(&frame[4]);
    uint8_t byte_count = frame[6];

    if (qty < 1u || qty > MULTI_MAX_REGS || byte_count != 2u * qty || len != MULTI_HDR_LEN + (size_t)byte_count) {
        return false;
    }
    ev->unit = frame[0];
    ev->fc = fc;
    ev->addr = rd_u16(&frame[2]);
    ev->count = qty;
    for (uint16_t i = 0; i < qty; i++) {
        ev->values[i] = rd_u16(&frame[7u + 2u * i]);
    }
    return true;
}

bool mb_sniff_confirms(const struct mb_write_event *ev, const uint8_t *frame, size_t len)
{
    if (len != FIXED_REQ_LEN || !crc_ok(frame, len) || frame[0] != ev->unit || frame[1] != ev->fc) {
        return false;
    }
    if (rd_u16(&frame[2]) != ev->addr) {
        return false;
    }
    if (ev->fc == FC_WRITE_MULTIPLE) {
        return rd_u16(&frame[4]) == ev->count;
    }
    return (ev->fc == FC_WRITE_COIL || ev->fc == FC_WRITE_HOLDING) && rd_u16(&frame[4]) == ev->values[0];
}
