/* The frame layer behind labkit's judge: every call returns what the participant's modbus.c
 * returned. The cases and the expected values are in suite.py, on the grader's side. */
#include "labkit_producer.h"
#include "modbus.h"

static void crc16(const lk_args *in)
{
    lk_ret_u64(mb_crc16(lk_bytes(in, 0), lk_len(in, 0)));
}

/* unit, fc, address, value, register values as bytes (high byte first), room in the buffer */
static void build_request(const lk_args *in)
{
    uint16_t vals[MB_WRITE_REGS_MAX] = {0};
    uint8_t out[MB_REQ_MAX] = {0};
    const uint8_t *raw = lk_bytes(in, 4);
    size_t count = lk_len(in, 4) / 2u;

    for (size_t i = 0; i < count && i < MB_WRITE_REGS_MAX; i++) {
        vals[i] = (uint16_t)(raw[2u * i] << 8 | raw[2u * i + 1u]);
    }
    size_t len = mb_build_request((uint8_t)lk_int(in, 0), (uint8_t)lk_int(in, 1), (uint16_t)lk_int(in, 2),
                                  (uint16_t)lk_int(in, 3), vals, out, (size_t)lk_int(in, 5));

    lk_ret_bytes(out, len <= sizeof(out) ? len : 0u);
}

/* unit, fc, frame: the verdict, the byte count and the exception code */
static void parse_response(const lk_args *in)
{
    uint8_t count = 0xEEu;
    uint8_t exception = 0xEEu;
    enum mb_parse verdict = mb_parse_response((uint8_t)lk_int(in, 0), (uint8_t)lk_int(in, 1), lk_bytes(in, 2),
                                              lk_len(in, 2), &count, &exception);

    lk_ret_u64(verdict);
    lk_ret_u64(count);
    lk_ret_u64(exception);
}

static void read_word(const lk_args *in)
{
    lk_ret_u64(mb_read_word(lk_bytes(in, 0), lk_len(in, 0), (size_t)lk_int(in, 1)));
}

static const lk_call calls[] = {
    {"crc16", crc16},
    {"build_request", build_request},
    {"parse_response", parse_response},
    {"read_word", read_word},
};

int main(void)
{
    return lk_serve(calls, sizeof calls / sizeof calls[0]);
}
