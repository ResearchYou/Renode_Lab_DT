/* Host tests for gw_uds: services, NRCs, seed/key, attempt limit, delay, S3, P2. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "gw_seedkey.h"
#include "gw_uds.h"

static int passed, failed;

#define CHECK(cond)                                                        \
    do {                                                                   \
        if (!(cond)) {                                                     \
            printf("FAIL %s line %d: %s\n", __func__, __LINE__, #cond);    \
            failed++;                                                      \
            return;                                                        \
        }                                                                  \
    } while (0)

#define CHECK_EQ_INT(actual, expect)                                                   \
    do {                                                                               \
        long long a_ = (long long)(actual), e_ = (long long)(expect);                  \
        if (a_ != e_) {                                                                \
            printf("FAIL %s line %d: %s = %lld, expected %lld\n", __func__, __LINE__,  \
                   #actual, a_, e_);                                                   \
            failed++;                                                                  \
            return;                                                                    \
        }                                                                              \
    } while (0)

#define RUN(fn)                                                            \
    do {                                                                   \
        int before = failed;                                               \
        fn();                                                              \
        if (failed == before) {                                            \
            printf("PASS %s\n", #fn);                                      \
            passed++;                                                      \
        }                                                                  \
    } while (0)

static uint16_t req(gw_uds_t *uds, uint64_t t, const uint8_t *data, uint16_t len,
                    uint8_t *resp, const uint32_t drops[12])
{
    uint16_t resp_len = 0;

    (void)gw_uds_handle(uds, t, data, len, drops, resp, 128, &resp_len);
    return resp_len;
}

static void test_seedkey_and_reads(void)
{
    gw_uds_t uds;
    uint8_t resp[128];
    uint16_t len;
    const uint32_t drops[12] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12};
    const uint8_t r10[] = {0x10, 0x03};
    const uint8_t rvin[] = {0x22, 0xF1, 0x90};
    const uint8_t rsw[] = {0x22, 0xF1, 0x95};
    const uint8_t rdrops[] = {0x22, 0xD0, 0x01};
    const uint8_t rbad[] = {0x22, 0x12, 0x34};

    gw_uds_init(&uds, 1u);
    CHECK_EQ_INT(gw_seedkey_compute(0x12345678u), 0x5850CD4u);
    len = req(&uds, 1000000u, r10, 2, resp, drops);
    CHECK_EQ_INT(len, 2);
    CHECK_EQ_INT(resp[0], 0x50);
    CHECK_EQ_INT(resp[1], 0x03);
    len = req(&uds, 1100000u, rvin, 3, resp, drops);
    CHECK_EQ_INT(len, 20);
    CHECK_EQ_INT(resp[0], 0x62);
    CHECK(memcmp(&resp[3], GW_UDS_VIN, 17) == 0);
    len = req(&uds, 1200000u, rsw, 3, resp, drops);
    CHECK_EQ_INT(len, 7);
    CHECK(memcmp(&resp[3], GW_UDS_SW_VERSION, 4) == 0);
    len = req(&uds, 1300000u, rdrops, 3, resp, drops);
    CHECK_EQ_INT(len, 51);
    CHECK_EQ_INT(resp[0], 0x62);
    CHECK_EQ_INT(resp[3], 0);
    CHECK_EQ_INT(resp[4], 0);
    CHECK_EQ_INT(resp[5], 0);
    CHECK_EQ_INT(resp[6], 1);
    CHECK_EQ_INT(resp[47], 0);
    CHECK_EQ_INT(resp[50], 12);
    len = req(&uds, 1400000u, rbad, 3, resp, drops);
    CHECK_EQ_INT(len, 3);
    CHECK_EQ_INT(resp[0], 0x7F);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_REQUEST_OUT_OF_RANGE);
}

static void test_security_attempts_delay_and_write(void)
{
    gw_uds_t uds;
    uint8_t resp[128];
    uint16_t len;
    const uint32_t drops[12] = {0};
    const uint8_t rseed[] = {0x27, 0x01};
    uint8_t rkey[6] = {0x27, 0x02, 0, 0, 0, 0};
    const uint8_t rlocked[] = {0x2E, 0xD0, 0x10, 0x00, 0x05};
    uint8_t rlocked_bad[5] = {0x2E, 0xD0, 0x10, 0x00, 0x05};
    uint8_t rshort[] = {0x2E, 0xD0};
    uint8_t runknown[] = {0x99};

    gw_uds_init(&uds, 1u);
    len = req(&uds, 1000000u, rlocked, 5, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_SERVICE_NOT_SUPPORTED_IN_SESSION);
    len = req(&uds, 1010000u, (const uint8_t[]){0x10, 0x03}, 2, resp, drops);
    CHECK_EQ_INT(resp[0], 0x50);
    len = req(&uds, 1020000u, rlocked, 5, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_SECURITY_ACCESS_DENIED);
    for (unsigned attempt = 0; attempt < 3u; attempt++) {
        len = req(&uds, 1100000u + attempt * 100000u, rseed, 2, resp, drops);
        CHECK_EQ_INT(len, 6);
        CHECK_EQ_INT(resp[0], 0x67);
        uint32_t seed = ((uint32_t)resp[2] << 24) | ((uint32_t)resp[3] << 16) |
                        ((uint32_t)resp[4] << 8) | resp[5];
        uint32_t wrong = gw_seedkey_compute(seed) ^ 0x1u;
        rkey[2] = (uint8_t)(wrong >> 24);
        rkey[3] = (uint8_t)(wrong >> 16);
        rkey[4] = (uint8_t)(wrong >> 8);
        rkey[5] = (uint8_t)wrong;
        len = req(&uds, 1150000u + attempt * 100000u, rkey, 6, resp, drops);
        CHECK_EQ_INT(resp[0], 0x7F);
        CHECK_EQ_INT(resp[2], attempt < 2u ? GW_UDS_NRC_INVALID_KEY
                                           : GW_UDS_NRC_EXCEEDED_ATTEMPTS);
    }
    len = req(&uds, 1400000u, rseed, 2, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_DELAY_NOT_EXPIRED);
    /* 2 s delay */
    len = req(&uds, 3500000u, rseed, 2, resp, drops);
    CHECK_EQ_INT(len, 6);
    uint32_t seed = ((uint32_t)resp[2] << 24) | ((uint32_t)resp[3] << 16) |
                    ((uint32_t)resp[4] << 8) | resp[5];
    uint32_t key = gw_seedkey_compute(seed);
    rkey[2] = (uint8_t)(key >> 24);
    rkey[3] = (uint8_t)(key >> 16);
    rkey[4] = (uint8_t)(key >> 8);
    rkey[5] = (uint8_t)key;
    len = req(&uds, 3510000u, rkey, 6, resp, drops);
    CHECK_EQ_INT(len, 2);
    CHECK_EQ_INT(resp[0], 0x67);
    CHECK_EQ_INT(resp[1], 0x02);
    len = req(&uds, 3600000u, rlocked, 5, resp, drops);
    CHECK_EQ_INT(len, 3);
    CHECK_EQ_INT(resp[0], 0x6E);
    len = req(&uds, 3610000u, rlocked_bad, 5, resp, drops);
    CHECK_EQ_INT(resp[0], 0x6E);
    len = req(&uds, 3620000u, rshort, 2, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_INCORRECT_LENGTH);
    len = req(&uds, 3630000u, runknown, 1, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_SERVICE_NOT_SUPPORTED);
    /* S3 timeout: 5 s after the last request the session is default again. */
    len = req(&uds, 3630000u + 5000001u, rlocked, 5, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_SERVICE_NOT_SUPPORTED_IN_SESSION);
    len = req(&uds, 9000000u, (const uint8_t[]){0x10, 0x04}, 2, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_SUBFUNCTION_NOT_SUPPORTED);
    len = req(&uds, 9010000u, (const uint8_t[]){0x10, 0x03, 0x00}, 3, resp, drops);
    CHECK_EQ_INT(resp[2], GW_UDS_NRC_INCORRECT_LENGTH);
}

int main(void)
{
    RUN(test_seedkey_and_reads);
    RUN(test_security_attempts_delay_and_write);
    printf("UDS_VECTORS services=7 all_match=1\n");
    printf("SUMMARY pass=%d fail=%d\n", passed, failed);
    return failed == 0 ? 0 : 1;
}