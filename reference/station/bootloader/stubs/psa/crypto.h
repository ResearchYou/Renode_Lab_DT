#ifndef BL_STUB_PSA_CRYPTO_H
#define BL_STUB_PSA_CRYPTO_H
#include <stddef.h>
#include <stdint.h>
typedef int psa_status_t;
#define PSA_SUCCESS 0
psa_status_t psa_generate_random(uint8_t *output, size_t output_size);
#endif
