/* SkyPatch boot-probe slot verification (header, hash, p256 signature). */
#ifndef BL_VERIFY_H
#define BL_VERIFY_H

#include <stddef.h>
#include <stdint.h>

#define BL_SLOT_A 0u
#define BL_SLOT_B 1u

/* RESULT codes of SPEC section 4 (also used for the bootloader's verify log). */
#define BL_RESULT_OK 0
#define BL_RESULT_BAD_SIGNATURE 1
#define BL_RESULT_DOWNGRADE 2
#define BL_RESULT_WRONG_SLOT 3
#define BL_RESULT_TRUNCATED 4
#define BL_RESULT_FLASH_ERROR 5
#define BL_RESULT_HASH_MISMATCH 6

struct bl_verify_result {
    int rc;
    uint32_t sha_us;
    uint32_t sig_us;
    uint32_t image_version;
    uint32_t load_address;
    uint32_t payload_size;
};

/* Verify the slot image at img (capacity bytes, normally SP_SLOT_SIZE) for slot A/B.
 * Checks magic, header version, target_slot, load address, size within the slot, SHA-256 over
 * header[0..0x1F] || payload and ECDSA-P256 over that digest with BL_FLEET_PUBKEY.
 * Returns 0 or the RESULT code; fills out when non-NULL. */
int bl_verify_mem(const uint8_t *img, size_t capacity, uint8_t slot,
                  struct bl_verify_result *out);

#endif
