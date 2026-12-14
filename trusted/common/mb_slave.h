/* Modbus RTU slave: request decoding, register callbacks, responses, write sniffing.
 *
 * The library is transport-free: the caller assembles frames with mb_frame, drops broken ones,
 * and feeds the rest to mb_slave_handle(). Nothing here allocates, prints or blocks.
 * Unit 0 is broadcast: writes are applied without a response, reads are ignored.
 */
#ifndef MB_SLAVE_H
#define MB_SLAVE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum mb_exc {
    MB_EX_NONE = 0,
    MB_EX_ILLEGAL_FUNCTION = 1,
    MB_EX_ILLEGAL_ADDRESS = 2,
    MB_EX_ILLEGAL_VALUE = 3,
    MB_EX_DEVICE_FAILURE = 4,
    MB_EX_BUSY = 6,
};

/* Callbacks implemented by the field node for its unit. A callback returns MB_EX_NONE on
 * success or an exception code, which is sent back unchanged. */
struct mb_regs {
    void *ctx;
    uint16_t n_coils, n_holding, n_input;
    enum mb_exc (*read_coil)(void *ctx, uint16_t addr, bool *val);
    enum mb_exc (*read_holding)(void *ctx, uint16_t addr, uint16_t *val);
    enum mb_exc (*read_input)(void *ctx, uint16_t addr, uint16_t *val);
    enum mb_exc (*write_coil)(void *ctx, uint16_t addr, bool val);
    enum mb_exc (*write_holding)(void *ctx, uint16_t addr, uint16_t val);
};

enum mb_result {
    MB_IGNORE_SHORT,
    MB_IGNORE_CRC,
    MB_IGNORE_OTHER_UNIT,
    MB_BROADCAST_DONE,
    MB_RESPOND,
    MB_RESPOND_EXCEPTION,
};

/* Handle one received frame. On MB_RESPOND / MB_RESPOND_EXCEPTION *resp_len holds the ready
 * response length (CRC included) and *fc_out / *exc_out the function code and exception. */
enum mb_result mb_slave_handle(uint8_t unit, const struct mb_regs *regs, const uint8_t *req, size_t len,
                               uint8_t *resp, size_t *resp_len, uint8_t *fc_out, enum mb_exc *exc_out);

/* Build a 5-byte exception response with CRC. Returns the response length. */
size_t mb_exception(uint8_t unit, uint8_t fc, enum mb_exc exc, uint8_t *resp);

/* A valid master write request overheard on the bus. fc says what was written: 0x05 a coil
 * (values[0] is the raw 0xFF00 / 0x0000), 0x06 or 0x10 holding registers. */
struct mb_write_event {
    uint8_t unit, fc;
    uint16_t addr, count;
    uint16_t values[123];
};

/* True and fills ev when frame is a valid (CRC ok) master write request: FC 0x05, 0x06 or a
 * full 0x10 request. The 8-byte 0x10 response and every read are not requests. A 0x05/0x06
 * echo response is byte-identical to its request and also decodes as one. */
bool mb_sniff_write(const uint8_t *frame, size_t len, struct mb_write_event *ev);

/* True when frame is the addressed unit's normal (non-exception) response to the write ev:
 * the echo for 0x05/0x06, the start/quantity response for 0x10. Replicated plant copies apply
 * a write only once it is confirmed this way (a busy or rejected write changes nothing). */
bool mb_sniff_confirms(const struct mb_write_event *ev, const uint8_t *frame, size_t len);

#endif