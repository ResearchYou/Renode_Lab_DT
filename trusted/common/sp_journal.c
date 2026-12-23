#include "sp_journal.h"

#include "sp_crc32.h"

static void put_le32(uint8_t *out, uint32_t v)
{
    out[0] = (uint8_t)v;
    out[1] = (uint8_t)(v >> 8);
    out[2] = (uint8_t)(v >> 16);
    out[3] = (uint8_t)(v >> 24);
}

static uint32_t get_le32(const uint8_t *in)
{
    return (uint32_t)in[0] | ((uint32_t)in[1] << 8) | ((uint32_t)in[2] << 16) |
           ((uint32_t)in[3] << 24);
}

void sp_journal_pack(const struct sp_journal_record *r, uint8_t *out)
{
    uint32_t crc;

    put_le32(&out[0x00], SP_JOURNAL_MAGIC);
    put_le32(&out[0x04], r->generation);
    out[0x08] = r->active_slot;
    out[0x09] = r->pending_slot;
    out[0x0A] = r->trial;
    out[0x0B] = r->attempts;
    put_le32(&out[0x0C], r->security_counter);
    out[0x10] = r->ota_image_id;
    out[0x11] = 0;
    out[0x12] = 0;
    out[0x13] = 0;
    put_le32(&out[0x14], r->ota_progress);
    crc = sp_crc32(out, 0x18u);
    put_le32(&out[0x18], crc);
    out[0x1C] = 0xFFu;
    out[0x1D] = 0xFFu;
    out[0x1E] = 0xFFu;
    out[0x1F] = 0xFFu;
}

int sp_journal_unpack(const uint8_t *in, size_t len, struct sp_journal_record *r)
{
    if (len != SP_JOURNAL_RECORD_SIZE) {
        return -1;
    }
    r->magic = get_le32(&in[0x00]);
    r->generation = get_le32(&in[0x04]);
    r->active_slot = in[0x08];
    r->pending_slot = in[0x09];
    r->trial = in[0x0A];
    r->attempts = in[0x0B];
    r->security_counter = get_le32(&in[0x0C]);
    r->ota_image_id = in[0x10];
    r->ota_progress = get_le32(&in[0x14]);
    r->crc32 = get_le32(&in[0x18]);
    return 0;
}

int sp_journal_valid(const uint8_t *in, size_t len)
{
    if (len < SP_JOURNAL_RECORD_SIZE) {
        return 0;
    }
    if (get_le32(&in[0x00]) != SP_JOURNAL_MAGIC) {
        return 0;
    }
    return sp_crc32(in, 0x18u) == get_le32(&in[0x18]);
}

int sp_journal_newest(const uint8_t *page, size_t page_len)
{
    int best = -1;
    uint32_t best_gen = 0;

    for (size_t off = 0; off + SP_JOURNAL_RECORD_SIZE <= page_len;
         off += SP_JOURNAL_RECORD_SIZE) {
        const uint8_t *rec = &page[off];

        if (!sp_journal_valid(rec, SP_JOURNAL_RECORD_SIZE)) {
            continue;
        }
        if (best < 0 || get_le32(&rec[0x04]) >= best_gen) {
            best = (int)(off / SP_JOURNAL_RECORD_SIZE);
            best_gen = get_le32(&rec[0x04]);
        }
    }
    return best;
}
