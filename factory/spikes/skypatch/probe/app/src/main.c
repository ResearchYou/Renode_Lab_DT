#include <zephyr/kernel.h>
#include <psa/crypto.h>
int main(void)
{
    uint8_t h[32]; size_t n = 0;
    psa_status_t st = psa_crypto_init();
    uint64_t c0 = k_cycle_get_64();
    psa_status_t hs = psa_hash_compute(PSA_ALG_SHA_256, (const uint8_t *)0x08000000, 60 * 1024, h, sizeof(h), &n);
    uint64_t c1 = k_cycle_get_64();
    printk("PSA init=%d sha=%d n=%u cycles=%llu h0=%02x%02x\n", (int)st, (int)hs, (unsigned)n, (unsigned long long)(c1 - c0), h[0], h[1]);
    return 0;
}
