/* SkyPatch boot-state journal storage (see boot_state.h).
 *
 * Scans a page record by record with a 32-byte buffer, so the bootloader's .bss stays small
 * (a 16 KiB .bss made Renode's LoadELF zero sector 1 on every reset through the LOAD segment
 * physical address).
 */
#include "boot_state.h"

#include <string.h>

#define RECORDS_PER_PAGE (SP_JOURNAL_PAGE_SIZE / SP_JOURNAL_RECORD_SIZE)

struct page_info {
    int newest;      /* index of newest valid record, -1 when none */
    uint32_t gen;    /* generation of that record */
    int dirty;       /* non-0xFF bytes after the last valid record */
    int blank;       /* every byte is 0xFF */
};

static int read_record(const struct sp_boot_flash_ops *ops, uint8_t page, uint32_t idx,
                       uint8_t *rec)
{
    return ops->read(ops->ctx, page, idx * SP_JOURNAL_RECORD_SIZE, rec,
                     SP_JOURNAL_RECORD_SIZE);
}

static int record_blank(const uint8_t *rec)
{
    for (uint32_t i = 0u; i < SP_JOURNAL_RECORD_SIZE; i++) {
        if (rec[i] != 0xFFu) {
            return 0;
        }
    }
    return 1;
}

static int scan_page(const struct sp_boot_flash_ops *ops, uint8_t page, struct page_info *info)
{
    uint8_t rec[SP_JOURNAL_RECORD_SIZE];

    memset(info, 0, sizeof(*info));
    info->newest = -1;
    info->blank = 1;
    for (uint32_t i = 0u; i < RECORDS_PER_PAGE; i++) {
        if (read_record(ops, page, i, rec) != 0) {
            return -1;
        }
        if (record_blank(rec)) {
            continue;
        }
        info->blank = 0;
        if (sp_journal_valid(rec, SP_JOURNAL_RECORD_SIZE)) {
            struct sp_journal_record r;

            if (sp_journal_unpack(rec, SP_JOURNAL_RECORD_SIZE, &r) != 0) {
                return -1;
            }
            if (info->newest < 0 || r.generation >= info->gen) {
                info->newest = (int)i;
                info->gen = r.generation;
            }
        }
    }
    if (info->newest >= 0) {
        /* Dirty = any non-0xFF byte after the last valid record. */
        for (uint32_t i = (uint32_t)info->newest + 1u; i < RECORDS_PER_PAGE; i++) {
            if (read_record(ops, page, i, rec) != 0) {
                return -1;
            }
            if (!record_blank(rec)) {
                info->dirty = 1;
                break;
            }
        }
    } else if (!info->blank) {
        info->dirty = 1;
    }
    return 0;
}

void sp_boot_state_factory(struct sp_boot_state *st)
{
    memset(st, 0, sizeof(*st));
    st->active_slot = 0u;
    st->pending_slot = SP_BOOT_PENDING_NONE;
    st->trial = 0u;
    st->attempts = 0u;
    st->security_counter = 1u;
}

int sp_boot_state_load(const struct sp_boot_flash_ops *ops, struct sp_boot_state *st)
{
    struct page_info pages[2];
    uint8_t rec[SP_JOURNAL_RECORD_SIZE];
    int pick;

    sp_boot_state_factory(st);
    for (uint8_t p = 0u; p < 2u; p++) {
        if (scan_page(ops, p, &pages[p]) != 0) {
            return -1;
        }
    }
    if (pages[0].newest < 0 && pages[1].newest < 0) {
        if (pages[0].blank && !pages[0].dirty) {
            st->page = 0u;
            st->page_dirty = 0u;
        } else if (pages[1].blank && !pages[1].dirty) {
            st->page = 1u;
            st->page_dirty = 0u;
        } else {
            st->page = 0u;
            st->page_dirty = 1u;
        }
        st->next_index = 0u;
        return 0;
    }
    if (pages[0].newest < 0) {
        pick = 1;
    } else if (pages[1].newest < 0) {
        pick = 0;
    } else if (pages[0].gen >= pages[1].gen) {
        pick = 0;
    } else {
        pick = 1;
    }
    if (read_record(ops, (uint8_t)pick, (uint32_t)pages[pick].newest, rec) != 0) {
        return -1;
    }
    {
        struct sp_journal_record r;

        if (sp_journal_unpack(rec, SP_JOURNAL_RECORD_SIZE, &r) != 0) {
            return -1;
        }
        st->valid = 1u;
        st->active_slot = r.active_slot;
        st->pending_slot = r.pending_slot;
        st->trial = r.trial;
        st->attempts = r.attempts;
        st->generation = r.generation;
        st->security_counter = r.security_counter;
        st->ota_image_id = r.ota_image_id;
        st->ota_progress = r.ota_progress;
        st->page = (uint8_t)pick;
        st->next_index = (uint16_t)(pages[pick].newest + 1);
        st->page_dirty = (uint8_t)pages[pick].dirty;
    }
    return 0;
}

int sp_boot_state_append(const struct sp_boot_flash_ops *ops, struct sp_boot_state *st,
                         struct sp_journal_record *rec)
{
    uint8_t raw[SP_JOURNAL_RECORD_SIZE];
    uint8_t page;
    uint16_t index;
    int moved = 0;

    if (st->valid) {
        if (st->page_dirty || st->next_index >= SP_BOOT_MAX_RECORDS) {
            page = (uint8_t)(st->page ^ 1u);
            index = 0u;
            moved = 1;
        } else {
            page = st->page;
            index = st->next_index;
        }
    } else {
        /* Factory / no valid record: load() picked a clean blank page or flagged erase. */
        page = st->page;
        index = 0u;
        moved = st->page_dirty ? 1 : 0;
    }
    if (moved) {
        if (ops->erase_page(ops->ctx, page) != 0) {
            return -1;
        }
    }
    rec->magic = SP_JOURNAL_MAGIC;
    rec->generation = st->valid ? st->generation + 1u : 1u;
    sp_journal_pack(rec, raw);
    if (ops->program(ops->ctx, page, (uint32_t)index * SP_JOURNAL_RECORD_SIZE, raw, 24u) != 0) {
        return -1;
    }
    if (ops->before_commit != 0) {
        ops->before_commit(ops->ctx);
    }
    if (ops->program(ops->ctx, page, (uint32_t)index * SP_JOURNAL_RECORD_SIZE + 24u,
                     raw + 24u, 4u) != 0) {
        return -1;
    }
    st->valid = 1u;
    st->active_slot = rec->active_slot;
    st->pending_slot = rec->pending_slot;
    st->trial = rec->trial;
    st->attempts = rec->attempts;
    st->generation = rec->generation;
    st->security_counter = rec->security_counter;
    st->ota_image_id = rec->ota_image_id;
    st->ota_progress = rec->ota_progress;
    st->page = page;
    st->next_index = (uint16_t)(index + 1u);
    st->page_dirty = 0u;
    return 0;
}