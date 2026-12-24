/* SkyPatch reference slot verification: header, SHA-256, p256 signature and anti-rollback
 * security counter (SPEC section 5 item 2). Shared result codes with SPEC section 4. */
#ifndef OTA_VERIFY_H
#define OTA_VERIFY_H

#include <stddef.h>
#include <stdint.h>

#define OTA_SLOT_A 0u
#define OTA_SLOT_B 1u

#define OTA_RESULT_OK 0
#define OTA_RESULT_BAD_SIGNATURE 1
#define OTA_RESULT_DOWNGRADE 2
#define OTA_RESULT_WRONG_SLOT 3
#define OTA_RESULT_TRUNCATED 4
#define OTA_RESULT_FLASH_ERROR 5
#define OTA_RESULT_HASH_MISMATCH 6

struct ota_verify_result {
    int rc;
    uint32_t sha_us;
    uint32_t sig_us;
    uint32_t image_version;
    uint32_t load_address;
    uint32_t payload_size;
    uint32_t security_counter;
};

/* Verify the slot image at img (capacity bytes) for slot A/B; the image's security_counter
 * must not be lower than min_counter (equal is accepted; v2-bad carries counter 2 like v2;
 * lower gives OTA_RESULT_DOWNGRADE after the signature check passes). */
int ota_verify_mem(const uint8_t *img, size_t capacity, uint8_t slot, uint32_t min_counter,
                   struct ota_verify_result *out);

/* Verify the slot's flash image. */
int ota_verify_slot(uint8_t slot, uint32_t min_counter, struct ota_verify_result *out);

#endif