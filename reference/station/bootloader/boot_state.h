/* SkyPatch boot-state journal (reference station, shared by bootloader and app).
 *
 * Records are the 32-byte sp_journal.h records in flash sectors 1 and 2 (16 KiB pages).
 * Flash access goes through the three caller-provided operations; this file has no Zephyr or
 * board register calls.
 *
 * Commit discipline: sp_journal_pack() puts the CRC-32 at 0x18..0x1B and pads 0x1C..0x1F with
 * 0xFF. The board can only clear bits, so the last meaningful word (the CRC, bytes 24..27) is
 * the commit word: the record body (bytes 0..23) is programmed first and the CRC word last.
 * A cut inside either program leaves the CRC wrong or the magic/body incomplete and the record
 * is ignored; the bytes after the last valid record then mark that page dirty.
 */
#ifndef SP_BOOT_STATE_H
#define SP_BOOT_STATE_H

#include <stddef.h>
#include <stdint.h>

#include "sp_journal.h"

#define SP_BOOT_PENDING_NONE 0xFFu
/* One record slot per page stays free: a page is full after 511 records. */
#define SP_BOOT_MAX_RECORDS ((SP_JOURNAL_PAGE_SIZE / SP_JOURNAL_RECORD_SIZE) - 1u)

struct sp_boot_flash_ops {
    int (*read)(void *ctx, uint8_t page, uint32_t off, uint8_t *buf, size_t len);
    int (*program)(void *ctx, uint8_t page, uint32_t off, const uint8_t *data, size_t len);
    int (*erase_page)(void *ctx, uint8_t page);
    /* Optional: called between the body program and the commit (CRC) word. */
    void (*before_commit)(void *ctx);
    void *ctx;
};

struct sp_boot_state {
    uint8_t valid; /* 0: no valid record anywhere (factory state) */
    uint8_t active_slot;
    uint8_t pending_slot;
    uint8_t trial;
    uint8_t attempts;
    uint32_t generation;
    uint32_t security_counter;
    uint8_t ota_image_id;
    uint32_t ota_progress;
    uint8_t page;      /* page holding the newest valid record (0 or 1) */
    uint16_t next_index; /* next free record index in `page` */
    uint8_t page_dirty;  /* newest page has non-0xFF bytes after its last valid record */
};

void sp_boot_state_factory(struct sp_boot_state *st);

/* Read both pages and select the newest valid record (highest generation). */
int sp_boot_state_load(const struct sp_boot_flash_ops *ops, struct sp_boot_state *st);

/* Append the record described by rec (magic/generation/crc are filled in here). The state is
 * updated on success. A dirty or full page moves the append to the other page after erasing
 * it; the only valid record is never on the page that is erased. */
int sp_boot_state_append(const struct sp_boot_flash_ops *ops, struct sp_boot_state *st,
                         struct sp_journal_record *rec);

#endif