/* SkyPatch slot image header (spec section 3).
 *
 * Header: 1 KiB at slot offset 0, little-endian.
 *   0x00 magic 0x53504B31, 0x04 header_version 1, 0x08 image_version, 0x0C security_counter,
 *   0x10 load_address, 0x14 payload_size, 0x18 target_slot, 0x1C flags,
 *   0x20 sha256(header[0..0x1F] || payload), 0x40 ecdsa-p256 signature (r||s),
 *   0x80 vector word (offset 0x400 | count << 16), 0x100..0x3FF reserved 0xFF.
 * Payload at slot offset 0x400. Signature verification is not here (mbedTLS in the bootloader).
 */
#ifndef SP_IMAGE_H
#define SP_IMAGE_H

#include <stddef.h>
#include <stdint.h>

#define SP_IMAGE_MAGIC 0x53504B31u
#define SP_HEADER_VERSION 1u
#define SP_HEADER_SIZE 1024u
#define SP_HEADER_HASHED 0x20u
#define SP_SIG_LEN 64u
#define SP_HASH_LEN 32u
#define SP_PAYLOAD_OFFSET 0x400u
#define SP_VECTOR_OFFSET 0x400u
#define SP_VECTOR_COUNT 98u
#define SP_VECTOR_WORD (SP_VECTOR_OFFSET | (SP_VECTOR_COUNT << 16))
#define SP_FLAG_REQUIRES_CONFIRM 0x1u

#define SP_SLOT_A_BASE 0x08020000u
#define SP_SLOT_B_BASE 0x08040000u
#define SP_SLOT_SIZE 0x20000u
#define SP_SLOT_PAYLOAD_MAX (SP_SLOT_SIZE - SP_PAYLOAD_OFFSET)

#define SP_IMAGE_OK 0
#define SP_IMAGE_ERR_MAGIC -1
#define SP_IMAGE_ERR_VERSION -2
#define SP_IMAGE_ERR_SLOT -3
#define SP_IMAGE_ERR_LOAD_ADDR -4
#define SP_IMAGE_ERR_SIZE -5
#define SP_IMAGE_ERR_VECTOR -6
#define SP_IMAGE_ERR_HASH -7

struct sp_image_header {
    uint32_t magic;
    uint32_t header_version;
    uint32_t image_version;
    uint32_t security_counter;
    uint32_t load_address;
    uint32_t payload_size;
    uint8_t target_slot;
    uint32_t flags;
    uint8_t sha256[SP_HASH_LEN];
    uint8_t signature[SP_SIG_LEN];
    uint32_t vector_offset;
    uint32_t vector_count;
};

uint32_t sp_slot_base(uint8_t slot);

/* Pack the 1 KiB header into out (SP_HEADER_SIZE bytes): reserved 0x100..0x3FF filled with 0xFF. */
void sp_header_pack(const struct sp_image_header *h, uint8_t *out);

/* Parse the 1 KiB header from in. Returns 0, or -1 on size. */
int sp_header_parse(const uint8_t *in, size_t len, struct sp_image_header *h);

/* Field checks of the spec: magic, header version, target slot, load address, payload size and
 * vector word. Returns SP_IMAGE_OK or the first SP_IMAGE_ERR_* that fails. */
int sp_image_check_header(const struct sp_image_header *h, uint8_t slot);

/* Hash header[0..0x1F] || payload and compare with the header's digest. */
int sp_image_check_hash(const uint8_t header[SP_HEADER_SIZE], const struct sp_image_header *h,
                        const uint8_t *payload, size_t payload_len);

/* All of the above over the slot image bytes loaded at base. */
int sp_image_check(const uint8_t *image, size_t image_len, uint8_t slot);

/* Digest the image header stores: sha256(header[0..0x1F] || payload) into out. */
void sp_image_hash(const uint8_t header[SP_HEADER_SIZE], const uint8_t *payload, size_t payload_len,
                   uint8_t out[SP_HASH_LEN]);

#endif