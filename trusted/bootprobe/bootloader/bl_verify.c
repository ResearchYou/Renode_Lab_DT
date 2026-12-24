/* SkyPatch boot-probe slot verification: header, SHA-256 and ECDSA-P256 (p256-m). */
#include "bl_verify.h"

#include "bl_hw.h"
#include "bl_pubkey.h"
#include "p256-m.h"
#include "sp_image.h"
#include "sp_sha256.h"
#include "stubs/mbedtls/platform_util.h"
#include "stubs/psa/crypto.h"

/* p256-m.c references zeroization and (in unused sign/keygen functions) psa_generate_random.
 * The bootloader only verifies; the random stub is never called. */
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

int bl_verify_mem(const uint8_t *img, size_t capacity, uint8_t slot,
                  struct bl_verify_result *out)
{
    struct sp_image_header h;
    struct sp_sha256 hash;
    uint8_t digest[SP_HASH_LEN];
    uint32_t t0, t1;
    int hc;
    int rc;

    if (out != 0) {
        out->rc = BL_RESULT_TRUNCATED;
        out->sha_us = 0u;
        out->sig_us = 0u;
        out->image_version = 0u;
        out->load_address = 0u;
        out->payload_size = 0u;
    }
    if (img == 0 || out == 0 || capacity < SP_HEADER_SIZE) {
        return BL_RESULT_TRUNCATED;
    }
    if (sp_header_parse(img, SP_HEADER_SIZE, &h) != 0) {
        out->rc = BL_RESULT_TRUNCATED;
        return out->rc;
    }
    out->image_version = h.image_version;
    out->load_address = h.load_address;
    out->payload_size = h.payload_size;

    hc = sp_image_check_header(&h, slot);
    if (hc != SP_IMAGE_OK) {
        rc = (hc == SP_IMAGE_ERR_SLOT) ? BL_RESULT_WRONG_SLOT : BL_RESULT_TRUNCATED;
        out->rc = rc;
        return rc;
    }
    if (h.payload_size > capacity - SP_HEADER_SIZE) {
        out->rc = BL_RESULT_TRUNCATED;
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
            (void)bl_time_us(); /* poll the 24-bit SysTick counter to accumulate wraps */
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
            out->rc = BL_RESULT_HASH_MISMATCH;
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
    rc = (rc == P256_SUCCESS) ? BL_RESULT_OK : BL_RESULT_BAD_SIGNATURE;
    out->rc = rc;
    return rc;
}
