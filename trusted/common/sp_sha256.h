/* SHA-256 (FIPS 180-4), written for the SkyPatch common library.
 *
 * Streaming interface so the image check can hash the header fields and then the payload without
 * a buffer. Pure C11: nothing here allocates, prints or blocks.
 */
#ifndef SP_SHA256_H
#define SP_SHA256_H

#include <stddef.h>
#include <stdint.h>

#define SP_SHA256_LEN 32u
#define SP_SHA256_BLOCK 64u

struct sp_sha256 {
    uint32_t h[8];
    uint64_t total_bits;
    uint8_t block[SP_SHA256_BLOCK];
    size_t have;
};

void sp_sha256_init(struct sp_sha256 *ctx);
void sp_sha256_update(struct sp_sha256 *ctx, const uint8_t *data, size_t len);
void sp_sha256_final(struct sp_sha256 *ctx, uint8_t out[SP_SHA256_LEN]);

/* One-shot digest of buf. */
void sp_sha256(const uint8_t *buf, size_t len, uint8_t out[SP_SHA256_LEN]);

#endif