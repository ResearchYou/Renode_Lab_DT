#include "sp_image.h"

#include <string.h>

#include "sp_sha256.h"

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

uint32_t sp_slot_base(uint8_t slot)
{
    return slot == 0u ? SP_SLOT_A_BASE : SP_SLOT_B_BASE;
}

void sp_header_pack(const struct sp_image_header *h, uint8_t *out)
{
    memset(out, 0xFF, SP_HEADER_SIZE);
    put_le32(&out[0x00], h->magic);
    put_le32(&out[0x04], h->header_version);
    put_le32(&out[0x08], h->image_version);
    put_le32(&out[0x0C], h->security_counter);
    put_le32(&out[0x10], h->load_address);
    put_le32(&out[0x14], h->payload_size);
    out[0x18] = h->target_slot;
    put_le32(&out[0x1C], h->flags);
    memcpy(&out[0x20], h->sha256, SP_HASH_LEN);
    memcpy(&out[0x40], h->signature, SP_SIG_LEN);
    put_le32(&out[0x80], h->vector_offset | (h->vector_count << 16));
}

int sp_header_parse(const uint8_t *in, size_t len, struct sp_image_header *h)
{
    if (len < SP_HEADER_SIZE) {
        return -1;
    }
    h->magic = get_le32(&in[0x00]);
    h->header_version = get_le32(&in[0x04]);
    h->image_version = get_le32(&in[0x08]);
    h->security_counter = get_le32(&in[0x0C]);
    h->load_address = get_le32(&in[0x10]);
    h->payload_size = get_le32(&in[0x14]);
    h->target_slot = in[0x18];
    h->flags = get_le32(&in[0x1C]);
    memcpy(h->sha256, &in[0x20], SP_HASH_LEN);
    memcpy(h->signature, &in[0x40], SP_SIG_LEN);
    h->vector_offset = get_le32(&in[0x80]) & 0xFFFFu;
    h->vector_count = get_le32(&in[0x80]) >> 16;
    return 0;
}

int sp_image_check_header(const struct sp_image_header *h, uint8_t slot)
{
    if (h->magic != SP_IMAGE_MAGIC) {
        return SP_IMAGE_ERR_MAGIC;
    }
    if (h->header_version != SP_HEADER_VERSION) {
        return SP_IMAGE_ERR_VERSION;
    }
    if (h->target_slot != slot || slot > 1u) {
        return SP_IMAGE_ERR_SLOT;
    }
    if (h->load_address != sp_slot_base(slot) + SP_PAYLOAD_OFFSET) {
        return SP_IMAGE_ERR_LOAD_ADDR;
    }
    if (h->payload_size == 0u || h->payload_size > SP_SLOT_PAYLOAD_MAX) {
        return SP_IMAGE_ERR_SIZE;
    }
    if (h->vector_offset != SP_VECTOR_OFFSET || h->vector_count != SP_VECTOR_COUNT) {
        return SP_IMAGE_ERR_VECTOR;
    }
    return SP_IMAGE_OK;
}

void sp_image_hash(const uint8_t header[SP_HEADER_SIZE], const uint8_t *payload, size_t payload_len,
                   uint8_t out[SP_HASH_LEN])
{
    struct sp_sha256 ctx;

    sp_sha256_init(&ctx);
    sp_sha256_update(&ctx, header, SP_HEADER_HASHED);
    sp_sha256_update(&ctx, payload, payload_len);
    sp_sha256_final(&ctx, out);
}

int sp_image_check_hash(const uint8_t header[SP_HEADER_SIZE], const struct sp_image_header *h,
                        const uint8_t *payload, size_t payload_len)
{
    uint8_t digest[SP_HASH_LEN];

    sp_image_hash(header, payload, payload_len, digest);
    return memcmp(digest, h->sha256, SP_HASH_LEN) == 0 ? SP_IMAGE_OK : SP_IMAGE_ERR_HASH;
}

int sp_image_check(const uint8_t *image, size_t image_len, uint8_t slot)
{
    struct sp_image_header h;
    int rc;

    if (image_len < SP_HEADER_SIZE) {
        return SP_IMAGE_ERR_SIZE;
    }
    if (sp_header_parse(image, image_len, &h) != 0) {
        return SP_IMAGE_ERR_SIZE;
    }
    rc = sp_image_check_header(&h, slot);
    if (rc != SP_IMAGE_OK) {
        return rc;
    }
    if (image_len - SP_HEADER_SIZE < h.payload_size) {
        return SP_IMAGE_ERR_SIZE;
    }
    return sp_image_check_hash(image, &h, image + SP_HEADER_SIZE, h.payload_size);
}