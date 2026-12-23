/* SkyPatch radio framing and section 4 payloads (spec section 4).
 *
 * Frame: 0x7E | dst | src | type | seq | len_lo | len_hi | payload (len bytes) | crc32 (LE).
 * The CRC-32/IEEE covers dst..payload. Pure C11: nothing here allocates, prints or blocks.
 *
 * Payload layouts (little-endian; u8 = 1 byte, u16 = 2 bytes, u32 = 4 bytes):
 *   0x01 HELLO     u16 version | u8 slot | u8 reset_reason | u16 boot_count | u32 security_counter
 *                                                                              (10 bytes)
 *   0x02 OFFER     u16 version | u32 security_counter | u32 size | u8 slot | u8 image_id
 *                                                                              (12 bytes)
 *   0x03 GET       u8 image_id | u32 offset | u16 max_bytes                       (7 bytes)
 *   0x04 DATA      u8 image_id | u32 offset | u8 data[512]                       (5..517 bytes)
 *   0x05 RESULT    u8 image_id | u8 code                                          (2 bytes)
 *   0x06 CONFIRMED u16 version | u8 slot | u8 image_id                            (4 bytes)
 *   0x07 STATUS    none                                                           (0 bytes)
 */
#ifndef SP_FRAME_H
#define SP_FRAME_H

#include <stddef.h>
#include <stdint.h>

#define SP_SYNC 0x7Eu
#define SP_HEADER_LEN 7u /* sync + dst + src + type + seq + two length bytes */
#define SP_OVERHEAD 11u /* header + four CRC bytes */
#define SP_MAX_PAYLOAD 517u /* DATA: 1 + 4 + 512 */
#define SP_MAX_FRAME (SP_MAX_PAYLOAD + SP_OVERHEAD)
#define SP_MAX_DATA 512u

#define SP_ADDR_GATEWAY 0x10u
#define SP_ADDR_STATION_MIN 0x01u
#define SP_ADDR_STATION_MAX 0x03u
#define SP_ADDR_BROADCAST 0xFFu

#define SP_T_HELLO 0x01u
#define SP_T_OFFER 0x02u
#define SP_T_GET 0x03u
#define SP_T_DATA 0x04u
#define SP_T_RESULT 0x05u
#define SP_T_CONFIRMED 0x06u
#define SP_T_STATUS 0x07u

#define SP_SLOT_A 0u
#define SP_SLOT_B 1u

#define SP_RESULT_OK 0u
#define SP_RESULT_BAD_SIGNATURE 1u
#define SP_RESULT_DOWNGRADE 2u
#define SP_RESULT_WRONG_SLOT 3u
#define SP_RESULT_TRUNCATED 4u
#define SP_RESULT_FLASH_ERROR 5u
#define SP_RESULT_HASH_MISMATCH 6u

#define SP_HELLO_LEN 10u
#define SP_OFFER_LEN 12u
#define SP_GET_LEN 7u
#define SP_DATA_HDR_LEN 5u
#define SP_DATA_MAX_LEN (SP_DATA_HDR_LEN + SP_MAX_DATA)
#define SP_RESULT_LEN 2u
#define SP_CONFIRMED_LEN 4u
#define SP_STATUS_LEN 0u

struct sp_frame {
    uint8_t dst;
    uint8_t src;
    uint8_t type;
    uint8_t seq;
    size_t len;
    const uint8_t *payload;
};

/* Serialise a frame into out (cap bytes or more). Returns the frame length, or 0 when len is over
 * SP_MAX_PAYLOAD or the frame does not fit cap. */
size_t sp_frame_build(uint8_t dst, uint8_t src, uint8_t type, uint8_t seq, const uint8_t *payload,
                      size_t len, uint8_t *out, size_t cap);

/* Byte-at-a-time parser; feed one byte per call. */
struct sp_parser {
    uint8_t buf[SP_MAX_PAYLOAD + SP_OVERHEAD + 8u]; /* headroom for unsynced bytes */
    size_t have;     /* bytes in buf */
    size_t consumed; /* bytes of a delivered frame, still at the front until the next feed */
    uint32_t crc_errors;
    uint32_t len_errors;
    uint32_t sync_skips;
};

void sp_parser_init(struct sp_parser *p);

/* Feed one received byte. Returns 1 when a good frame is available (the payload points into
 * p->buf, valid until the next feed), 0 otherwise. A call hands out at most one frame: when a
 * rescan uncovers two complete frames, the second comes out on the next call, before that call's
 * byte is looked at. */
int sp_parser_feed(struct sp_parser *p, uint8_t byte, struct sp_frame *frame);

/* ---- section 4 payloads ----------------------------------------------------------------- */

struct sp_hello {
    uint16_t version;
    uint8_t slot;
    uint8_t reset_reason;
    uint16_t boot_count;
    uint32_t security_counter;
};

struct sp_offer {
    uint16_t version;
    uint32_t security_counter;
    uint32_t size;
    uint8_t slot;
    uint8_t image_id;
};

struct sp_get {
    uint8_t image_id;
    uint32_t offset;
    uint16_t max_bytes;
};

struct sp_result {
    uint8_t image_id;
    uint8_t code;
};

struct sp_confirmed {
    uint16_t version;
    uint8_t slot;
    uint8_t image_id;
};

size_t sp_hello_pack(const struct sp_hello *m, uint8_t *out);
int sp_hello_unpack(const uint8_t *in, size_t len, struct sp_hello *m);

size_t sp_offer_pack(const struct sp_offer *m, uint8_t *out);
int sp_offer_unpack(const uint8_t *in, size_t len, struct sp_offer *m);

size_t sp_get_pack(const struct sp_get *m, uint8_t *out);
int sp_get_unpack(const uint8_t *in, size_t len, struct sp_get *m);

/* DATA: the header goes to out (SP_DATA_HDR_LEN bytes) and data (0..SP_MAX_DATA bytes) follows it.
 * Unpack returns the number of data bytes, or -1 when len is not 5..SP_DATA_MAX_LEN. */
size_t sp_data_pack(uint8_t image_id, uint32_t offset, const uint8_t *data, size_t data_len,
                    uint8_t *out);
int sp_data_unpack(const uint8_t *in, size_t len, uint8_t *image_id, uint32_t *offset,
                   const uint8_t **data);

size_t sp_result_pack(const struct sp_result *m, uint8_t *out);
int sp_result_unpack(const uint8_t *in, size_t len, struct sp_result *m);

size_t sp_confirmed_pack(const struct sp_confirmed *m, uint8_t *out);
int sp_confirmed_unpack(const uint8_t *in, size_t len, struct sp_confirmed *m);

/* True when in is a payload whose length fits its type (STATUS: len 0). */
int sp_payload_len_ok(uint8_t type, size_t len);

#endif