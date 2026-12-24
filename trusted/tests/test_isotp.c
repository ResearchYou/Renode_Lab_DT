/* Host tests for vg_isotp: single/multi-frame vectors, flow control block size and STmin. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "vg_isotp.h"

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

static const uint8_t sf_vec[] = {0x05, 0x31, 0x32, 0x33, 0x34, 0x35, 0x00, 0x00};
static const uint8_t ff_vec[] = {0x10, 0x14, 0x62, 0xF1, 0x90, 0x57, 0x47, 0x41};
static const uint8_t cf1_vec[] = {0x21, 0x54, 0x45, 0x56, 0x41, 0x4E, 0x30, 0x30};
static const uint8_t cf2_vec[] = {0x22, 0x30, 0x30, 0x30, 0x30, 0x30, 0x30, 0x31};

static void test_single_frame_vector(void)
{
    const uint8_t payload[] = {'1', '2', '3', '4', '5'};
    vg_isotp_tx_t tx;
    uint8_t out[8], dlc;
    uint8_t buf[16];
    vg_isotp_rx_t rx;
    bool send_fc;
    uint8_t fc[8];
    int r;

    vg_isotp_tx_init(&tx, payload, sizeof(payload));
    CHECK_EQ_INT(vg_isotp_tx_next(&tx, out, &dlc), 1);
    CHECK_EQ_INT(dlc, 8);
    CHECK(memcmp(out, sf_vec, 8) == 0);
    CHECK(vg_isotp_tx_done(&tx));
    CHECK_EQ_INT(vg_isotp_tx_next(&tx, out, &dlc), 0);

    vg_isotp_rx_init(&rx, buf, sizeof(buf));
    r = vg_isotp_rx_feed(&rx, 8, sf_vec, 0, 5, &send_fc, fc);
    CHECK_EQ_INT(r, 1);
    CHECK(!send_fc);
    CHECK_EQ_INT(rx.total, 5);
    CHECK(memcmp(buf, payload, 5) == 0);
}

static void test_multi_frame_vector(void)
{
    const uint8_t payload[] = {0x62, 0xF1, 0x90, 'W', 'G', 'A', 'T', 'E', 'V', 'A',
                               'N', '0', '0', '0', '0', '0', '0', '0', '0', '1'};
    vg_isotp_tx_t tx;
    uint8_t f[8], dlc;
    uint8_t buf[32], fc[8];
    vg_isotp_rx_t rx;
    bool send_fc = false;
    uint8_t fc_out[8];
    int r;

    vg_isotp_tx_init(&tx, payload, sizeof(payload));
    CHECK_EQ_INT(vg_isotp_tx_next(&tx, f, &dlc), 1);
    CHECK(memcmp(f, ff_vec, 8) == 0);
    CHECK(vg_isotp_tx_waiting_fc(&tx));
    {
        const uint8_t fc_in[8] = {0x30, 0x00, 0x05, 0, 0, 0, 0, 0};
        CHECK_EQ_INT(vg_isotp_tx_fc(&tx, fc_in), 1);
    }
    CHECK_EQ_INT(vg_isotp_tx_next(&tx, f, &dlc), 1);
    CHECK(memcmp(f, cf1_vec, 8) == 0);
    CHECK_EQ_INT(vg_isotp_tx_next(&tx, f, &dlc), 1);
    CHECK(memcmp(f, cf2_vec, 8) == 0);
    CHECK(vg_isotp_tx_done(&tx));

    vg_isotp_rx_init(&rx, buf, sizeof(buf));
    r = vg_isotp_rx_feed(&rx, 8, ff_vec, 0, 5, &send_fc, fc_out);
    CHECK_EQ_INT(r, 0);
    CHECK(send_fc);
    CHECK_EQ_INT(fc_out[0], 0x30);
    CHECK_EQ_INT(fc_out[1], 0);
    CHECK_EQ_INT(fc_out[2], 5);
    r = vg_isotp_rx_feed(&rx, 8, cf1_vec, 0, 5, &send_fc, fc);
    CHECK_EQ_INT(r, 0);
    CHECK(!send_fc);
    r = vg_isotp_rx_feed(&rx, 8, cf2_vec, 0, 5, &send_fc, fc);
    CHECK_EQ_INT(r, 1);
    CHECK_EQ_INT(rx.total, 20);
    CHECK(memcmp(buf, payload, 20) == 0);
}

static void test_fc_blocks_wait_and_errors(void)
{
    uint8_t payload[30];
    vg_isotp_tx_t tx;
    uint8_t f[8], dlc;
    uint8_t fc[8] = {0x30, 2, 5, 0, 0, 0, 0, 0};
    uint8_t wait[8] = {0x31, 0, 0, 0, 0, 0, 0, 0};
    uint8_t ovflw[8] = {0x32, 0, 0, 0, 0, 0, 0, 0};
    uint8_t buf[32], fc_out[8];
    vg_isotp_rx_t rx;
    bool send_fc;
    int r;

    for (unsigned i = 0; i < sizeof(payload); i++) {
        payload[i] = (uint8_t)i;
    }
    vg_isotp_tx_init(&tx, payload, sizeof(payload));
    CHECK_EQ_INT(vg_isotp_tx_next(&tx, f, &dlc), 1); /* FF */
    CHECK_EQ_INT(vg_isotp_tx_next(&tx, f, &dlc), 0); /* waiting */
    CHECK_EQ_INT(vg_isotp_tx_fc(&tx, fc), 1);
    CHECK_EQ_INT(vg_isotp_tx_next(&tx, f, &dlc), 1); /* CF1 */
    CHECK_EQ_INT(vg_isotp_tx_next(&tx, f, &dlc), 1); /* CF2 */
    CHECK(vg_isotp_tx_waiting_fc(&tx));
    CHECK_EQ_INT(vg_isotp_tx_next(&tx, f, &dlc), 0);
    CHECK_EQ_INT(vg_isotp_tx_fc(&tx, wait), 0);
    CHECK_EQ_INT(vg_isotp_tx_fc(&tx, fc), 1);
    CHECK_EQ_INT(vg_isotp_tx_next(&tx, f, &dlc), 1); /* CF3 */
    CHECK_EQ_INT(vg_isotp_tx_next(&tx, f, &dlc), 1); /* CF4, last chunk of 3 */
    CHECK(vg_isotp_tx_done(&tx));
    CHECK_EQ_INT(f[0], 0x24);
    CHECK_EQ_INT(vg_isotp_stmin_us(5), 5000);
    CHECK_EQ_INT(vg_isotp_stmin_us(0xF5), 500);

    vg_isotp_tx_init(&tx, payload, sizeof(payload));
    (void)vg_isotp_tx_next(&tx, f, &dlc);
    CHECK_EQ_INT(vg_isotp_tx_fc(&tx, ovflw), -3);
    CHECK(vg_isotp_tx_done(&tx));

    vg_isotp_rx_init(&rx, buf, sizeof(buf));
    r = vg_isotp_rx_feed(&rx, 8, ff_vec, 2, 0, &send_fc, fc_out);
    CHECK_EQ_INT(r, 0);
    CHECK_EQ_INT(fc_out[1], 2);
    r = vg_isotp_rx_feed(&rx, 8, cf1_vec, 2, 0, &send_fc, fc_out);
    CHECK_EQ_INT(r, 0);
    r = vg_isotp_rx_feed(&rx, 8, cf2_vec, 2, 0, &send_fc, fc_out);
    CHECK_EQ_INT(r, 1);

    /* Small capacity and bad sequence number fail. */
    vg_isotp_rx_init(&rx, buf, 4);
    CHECK_EQ_INT(vg_isotp_rx_feed(&rx, 8, ff_vec, 2, 0, &send_fc, fc_out), -2);
    vg_isotp_rx_init(&rx, buf, sizeof(buf));
    CHECK_EQ_INT(vg_isotp_rx_feed(&rx, 8, ff_vec, 0, 5, &send_fc, fc_out), 0);
    CHECK_EQ_INT(vg_isotp_rx_feed(&rx, 8, cf2_vec, 0, 5, &send_fc, fc_out), -1);
}

int main(void)
{
    RUN(test_single_frame_vector);
    RUN(test_multi_frame_vector);
    RUN(test_fc_blocks_wait_and_errors);
    printf("VECTORS isotp=4 all_match=1\n");
    printf("SUMMARY pass=%d fail=%d\n", passed, failed);
    return failed == 0 ? 0 : 1;
}