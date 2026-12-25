/* SkyPatch reference slot verification (bootloader and host tests): header, SHA-256,
 * ECDSA-P256 (p256-m) and the security counter rule. */
#include "ota_verify.h"

#include "bl_hw.h"
#include "bl_pubkey.h"
#include "p256-m.h"
#include "sp_image.h"
#include "sp_sha256.h"
#include "stubs/mbedtls/platform_util.h"
#include "stubs/psa/crypto.h"

void mbedtls_platform_zeroize(void *buf, size_t len)
{
    volatile uint8_t *p = (volatile uint8_t *)buf;

    while (len-- > 0u) {
        *p++ = 0;
    }
}

psa_status_t psa_generate_random(uint8_t *output, size_t output_size)
{
    (void)output;
    (void)output_size;
    return -1;
}

int ota_verify_mem(const uint8_t *img, size_t capacity, uint8_t slot, uint32_t min_counter,
                   struct ota_verify_result *out)
{
    struct sp_image_header h;
    struct sp_sha256 hash;
    uint8_t digest[SP_HASH_LEN];
    uint32_t t0, t1;
    int hc;
    int rc;

    if (out != 0) {
        out->rc = OTA_RESULT_TRUNCATED;
        out->sha_us = 0u;
        out->sig_us = 0u;
        out->image_version = 0u;
        out->load_address = 0u;
        out->payload_size = 0u;
        out->security_counter = 0u;
    }
    if (img == 0 || out == 0 || capacity < SP_HEADER_SIZE) {
        return OTA_RESULT_TRUNCATED;
    }
    if (sp_header_parse(img, SP_HEADER_SIZE, &h) != 0) {
        out->rc = OTA_RESULT_TRUNCATED;
        return out->rc;
    }
    out->image_version = h.image_version;
    out->load_address = h.load_address;
    out->payload_size = h.payload_size;
    out->security_counter = h.security_counter;

    hc = sp_image_check_header(&h, slot);
    if (hc != SP_IMAGE_OK) {
        rc = (hc == SP_IMAGE_ERR_SLOT) ? OTA_RESULT_WRONG_SLOT : OTA_RESULT_TRUNCATED;
        out->rc = rc;
        return rc;
    }
    if (h.payload_size > capacity - SP_HEADER_SIZE) {
        out->rc = OTA_RESULT_TRUNCATED;
        return out->rc;
    }

#ifdef BL_TIMING
    bl_printf("BL mark=sha_begin t_us=%u\n", bl_time_us());
#endif
    t0 = bl_time_us();
    sp_sha256_init(&hash);
    sp_sha256_update(&hash, img, SP_HEADER_HASHED);
    {
        const uint8_t *payload = img + SP_HEADER_SIZE;
        uint32_t off = 0u;

        while (off < h.payload_size) {
            uint32_t n = h.payload_size - off;

            if (n > 1024u) {
                n = 1024u;
            }
            sp_sha256_update(&hash, payload + off, n);
            off += n;
            (void)bl_time_us();
        }
    }
    sp_sha256_final(&hash, digest);
    t1 = bl_time_us();
    out->sha_us = t1 - t0;
#ifdef BL_TIMING
    bl_printf("BL mark=sha_end t_us=%u\n", t1);
#endif
    for (uint32_t i = 0u; i < SP_HASH_LEN; i++) {
        if (digest[i] != h.sha256[i]) {
            out->rc = OTA_RESULT_HASH_MISMATCH;
            return out->rc;
        }
    }

#ifdef BL_TIMING
    bl_printf("BL mark=sig_begin t_us=%u\n", bl_time_us());
#endif
    t0 = bl_time_us();
    rc = p256_ecdsa_verify(h.signature, BL_FLEET_PUBKEY, h.sha256, SP_HASH_LEN);
    t1 = bl_time_us();
    out->sig_us = t1 - t0;
#ifdef BL_TIMING
    bl_printf("BL mark=sig_end t_us=%u\n", t1);
#endif
    if (rc != P256_SUCCESS) {
        out->rc = OTA_RESULT_BAD_SIGNATURE;
        return out->rc;
    }
    if (h.security_counter < min_counter) {
        out->rc = OTA_RESULT_DOWNGRADE;
        return out->rc;
    }
    out->rc = OTA_RESULT_OK;
    return OTA_RESULT_OK;
}

int ota_verify_slot(uint8_t slot, uint32_t min_counter, struct ota_verify_result *out)
{
    uint32_t base = sp_slot_base(slot);

    return ota_verify_mem((const uint8_t *)(uintptr_t)base, SP_SLOT_SIZE, slot, min_counter, out);
}