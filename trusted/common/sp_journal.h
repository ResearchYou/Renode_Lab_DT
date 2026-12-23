/* SkyPatch boot-state journal record (spec section 5 item 3).
 *
 * 32-byte little-endian record:
 *   0x00 magic u32 = 0x53504A31 ("SPJ1") | 0x04 generation u32 | 0x08 active_slot u8 |
 *   0x09 pending_slot u8 | 0x0A trial u8 | 0x0B attempts u8 | 0x0C security_counter u32 |
 *   0x10 ota_image_id u8 | 0x11..0x13 reserved 0 | 0x14 ota_progress u32 | 0x18 crc32 u32 |
 *   0x1C..0x1F pad 0xFF.
 * The CRC-32/IEEE covers bytes 0x00..0x17. A record is committed by the final word (the last
 * 4-byte word written); a torn record fails the CRC and is ignored.
 */
#ifndef SP_JOURNAL_H
#define SP_JOURNAL_H

#include <stddef.h>
#include <stdint.h>

#define SP_JOURNAL_MAGIC 0x53504A31u
#define SP_JOURNAL_RECORD_SIZE 32u
#define SP_JOURNAL_PAGE_SIZE 16384u

struct sp_journal_record {
    uint32_t magic;
    uint32_t generation;
    uint8_t active_slot;
    uint8_t pending_slot;
    uint8_t trial;
    uint8_t attempts;
    uint32_t security_counter;
    uint8_t ota_image_id;
    uint32_t ota_progress;
    uint32_t crc32;
};

/* Pack a record (crc32 computed over bytes 0x00..0x17) into out (32 bytes). */
void sp_journal_pack(const struct sp_journal_record *r, uint8_t *out);

/* Parse a 32-byte record into r. Returns 0 on size, -1 otherwise. */
int sp_journal_unpack(const uint8_t *in, size_t len, struct sp_journal_record *r);

/* CRC-32/IEEE of bytes 0..23; the record is valid when magic and CRC match. */
int sp_journal_valid(const uint8_t *in, size_t len);

/* Index (in records, not bytes) of the newest valid record in a page image, or -1 when none is
 * valid. Ties on generation keep the later record (records are appended). */
int sp_journal_newest(const uint8_t *page, size_t page_len);

#endif