/* Host unit tests for the trusted SkyPatch common library.
 *
 * usage: ./test_main [name-substring]
 * Prints PASS name / FAIL name: why and exits 1 if any test fails.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../common/sp_crc32.h"
#include "../common/sp_frame.h"
#include "../common/sp_image.h"
#include "../common/sp_journal.h"
#include "../common/sp_sha256.h"

static int failures;
static const char *current;

#define FAIL_AT(...)                                      \
    do {                                                  \
        printf("FAIL %s (line %d): ", current, __LINE__); \
        printf(__VA_ARGS__);                              \
        printf("\n");                                     \
        failures++;                                       \
        return;                                           \
    } while (0)

#define CHECK(cond)                 \
    do {                            \
        if (!(cond)) {              \
            FAIL_AT("%s", #cond);   \
        }                           \
    } while (0)

#define CHECK_EQ(actual, expect)                                                                 \
    do {                                                                                         \
        long long a_ = (long long)(actual), e_ = (long long)(expect);                            \
        if (a_ != e_) {                                                                          \
            FAIL_AT("%s = %lld (0x%llx), expected %lld", #actual, a_, (unsigned long long)a_, e_); \
        }                                                                                        \
    } while (0)

#define PASS()                    \
    do {                          \
        printf("PASS %s\n", current); \
        fflush(stdout);           \
    } while (0)

static struct sp_parser parser;
static uint8_t frame_buf[SP_MAX_FRAME * 2];
static uint8_t header_buf[SP_HEADER_SIZE];
static uint8_t image_buf[SP_HEADER_SIZE + 4096];
static uint8_t page_buf[SP_JOURNAL_PAGE_SIZE];

static const uint8_t ABC_SHA256[32] = {
    0xba, 0x78, 0x16, 0xbf, 0x8f, 0x01, 0xcf, 0xea, 0x41, 0x41, 0x40, 0xde, 0x5d, 0xae, 0x22, 0x23,
    0xb0, 0x03, 0x61, 0xa3, 0x96, 0x17, 0x7a, 0x9c, 0xb4, 0x10, 0xff, 0x61, 0xf2, 0x00, 0x15, 0xad,
};
static const uint8_t EMPTY_SHA256[32] = {
    0xe3, 0xb0, 0xc4, 0x42, 0x98, 0xfc, 0x1c, 0x14, 0x9a, 0xfb, 0xf4, 0xc8, 0x99, 0x6f, 0xb9, 0x24,
    0x27, 0xae, 0x41, 0xe4, 0x64, 0x9b, 0x93, 0x4c, 0xa4, 0x95, 0x99, 0x1b, 0x78, 0x52, 0xb8, 0x55,
};

static void test_crc32_check_value(void)
{
    CHECK_EQ(sp_crc32((const uint8_t *)"123456789", 9), 0xCBF43926u);
    CHECK_EQ(sp_crc32((const uint8_t *)"", 0), 0u);
    CHECK_EQ(sp_crc32((const uint8_t *)"a", 1), 0xE8B7BE43u);
    PASS();
}

static void test_sha256_fips_vectors(void)
{
    uint8_t out[32];
    const uint8_t abc[] = "abc";

    sp_sha256((const uint8_t *)"", 0, out);
    CHECK(memcmp(out, EMPTY_SHA256, 32) == 0);
    sp_sha256(abc, 3, out);
    CHECK(memcmp(out, ABC_SHA256, 32) == 0);
    /* the 448-bit message: "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq" */
    const char *two_block = "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq";
    const uint8_t expect[32] = {0x24, 0x8d, 0x6a, 0x61, 0xd2, 0x06, 0x38, 0xb8, 0xe5, 0xc0, 0x26,
                                0x93, 0x0c, 0x3e, 0x60, 0x39, 0xa3, 0x3c, 0xe4, 0x59, 0x64, 0xff,
                                0x21, 0x67, 0xf6, 0xec, 0xed, 0xd4, 0x19, 0xdb, 0x06, 0xc1};
    sp_sha256((const uint8_t *)two_block, strlen(two_block), out);
    CHECK(memcmp(out, expect, 32) == 0);
    PASS();
}

static void test_frame_build_and_little_endian_layout(void)
{
    uint8_t payload[3] = {0xAA, 0xBB, 0xCC};
    size_t n = sp_frame_build(0x10, 0x01, SP_T_DATA, 0x07, payload, 3, frame_buf, sizeof(frame_buf));

    CHECK_EQ(n, 3 + SP_OVERHEAD);
    CHECK_EQ(frame_buf[0], SP_SYNC);
    CHECK_EQ(frame_buf[1], 0x10);
    CHECK_EQ(frame_buf[2], 0x01);
    CHECK_EQ(frame_buf[3], SP_T_DATA);
    CHECK_EQ(frame_buf[4], 0x07);
    CHECK_EQ(frame_buf[5], 3); /* len_lo */
    CHECK_EQ(frame_buf[6], 0); /* len_hi */
    CHECK_EQ(frame_buf[7], 0xAA);
    /* dst..payload is 6 header bytes after the sync plus 3 payload bytes */
    uint32_t crc = sp_crc32(&frame_buf[1], 6 + 3);
    CHECK_EQ(frame_buf[10], (uint8_t)crc);
    CHECK_EQ(frame_buf[11], (uint8_t)(crc >> 8));
    CHECK_EQ(frame_buf[12], (uint8_t)(crc >> 16));
    CHECK_EQ(frame_buf[13], (uint8_t)(crc >> 24));
    /* too long or too small a buffer */
    CHECK_EQ(sp_frame_build(0x10, 0x01, SP_T_DATA, 0, payload, SP_MAX_PAYLOAD + 1, frame_buf,
                            sizeof(frame_buf)),
             0);
    CHECK_EQ(sp_frame_build(0x10, 0x01, SP_T_DATA, 0, payload, 3, frame_buf, 13), 0);
    PASS();
}

static void test_frame_parser_delivers_and_counts(void)
{
    struct sp_frame f;
    uint8_t p[SP_HELLO_LEN] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10};
    uint8_t bad[SP_MAX_FRAME];
    size_t n, i;
    int got = 0;

    n = sp_frame_build(0x10, 0x02, SP_T_HELLO, 1, p, sizeof(p), frame_buf, sizeof(frame_buf));
    sp_parser_init(&parser);
    for (i = 0; i < n; i++) {
        got += sp_parser_feed(&parser, frame_buf[i], &f);
    }
    CHECK_EQ(got, 1);
    CHECK_EQ(f.dst, 0x10);
    CHECK_EQ(f.src, 0x02);
    CHECK_EQ(f.type, SP_T_HELLO);
    CHECK_EQ(f.len, sizeof(p));
    CHECK(memcmp(f.payload, p, sizeof(p)) == 0);
    CHECK_EQ(parser.crc_errors, 0);
    CHECK_EQ(parser.len_errors, 0);
    CHECK_EQ(parser.sync_skips, 0);

    memcpy(bad, frame_buf, n);
    bad[n - 1] ^= 0x01;
    sp_parser_init(&parser);
    got = 0;
    for (i = 0; i < n; i++) {
        got += sp_parser_feed(&parser, bad[i], &f);
    }
    CHECK_EQ(got, 0);
    CHECK_EQ(parser.crc_errors, 1);

    sp_parser_init(&parser);
    for (i = 0; i < 4; i++) {
        CHECK_EQ(sp_parser_feed(&parser, 0x00, &f), 0);
    }
    CHECK_EQ(parser.sync_skips, 4);
    PASS();
}

static void test_frame_parser_resyncs_to_second_frame(void)
{
    struct sp_frame f;
    uint8_t p[SP_RESULT_LEN] = {0x5A, SP_RESULT_OK};
    uint8_t stream[SP_MAX_FRAME * 2];
    size_t n1, n2, i;
    int got = 0;

    /* a bad frame (CRC flipped) followed by a good one: the rescan finds the good one */
    n1 = sp_frame_build(0x01, 0x10, SP_T_RESULT, 1, p, sizeof(p), stream, sizeof(stream));
    stream[n1 - 1] ^= 0x01u;
    n2 = sp_frame_build(0x02, 0x10, SP_T_RESULT, 2, p, sizeof(p), stream + n1,
                        sizeof(stream) - n1);
    sp_parser_init(&parser);
    for (i = 0; i < n1 + n2; i++) {
        if (sp_parser_feed(&parser, stream[i], &f)) {
            got++;
            CHECK_EQ(f.seq, 2);
            CHECK_EQ(f.dst, 0x02);
        }
    }
    CHECK_EQ(got, 1);
    CHECK_EQ(parser.crc_errors, 1);
    PASS();
}

static void test_frame_len_error(void)
{
    struct sp_frame f;
    uint8_t over[SP_OVERHEAD] = {SP_SYNC, 0x01, 0x02, SP_T_GET, 0, 0, 0, 0, 0, 0, 0};
    over[5] = (uint8_t)((SP_MAX_PAYLOAD + 1) & 0xFF);
    over[6] = (uint8_t)((SP_MAX_PAYLOAD + 1) >> 8);
    sp_parser_init(&parser);
    for (size_t i = 0; i < sizeof(over); i++) {
        CHECK_EQ(sp_parser_feed(&parser, over[i], &f), 0);
    }
    CHECK_EQ(parser.len_errors, 1);
    PASS();
}

static void test_payload_roundtrips(void)
{
    uint8_t buf[SP_DATA_MAX_LEN];
    uint8_t image_id;
    uint32_t offset;
    const uint8_t *data = NULL;
    struct sp_hello hello = {.version = 0x0201, .slot = SP_SLOT_B, .reset_reason = 0x0C,
                             .boot_count = 0x1234, .security_counter = 0xDEADBEEFu};
    struct sp_hello hello2;
    struct sp_offer offer = {.version = 0x0301, .security_counter = 3, .size = 0xABCDu,
                             .slot = SP_SLOT_A, .image_id = 9};
    struct sp_offer offer2;
    struct sp_get get = {.image_id = 5, .offset = 0x1234u, .max_bytes = 512};
    struct sp_get get2;
    struct sp_result res = {.image_id = 5, .code = SP_RESULT_TRUNCATED};
    struct sp_result res2;
    struct sp_confirmed conf = {.version = 0x0200, .slot = SP_SLOT_A, .image_id = 7};
    struct sp_confirmed conf2;
    uint8_t data_in[4] = {1, 2, 3, 4};

    CHECK_EQ(sp_hello_pack(&hello, buf), SP_HELLO_LEN);
    CHECK_EQ(buf[0], 0x01);
    CHECK_EQ(buf[1], 0x02);
    CHECK_EQ(buf[6], 0xEF); /* security_counter LE low byte */
    CHECK_EQ(sp_hello_unpack(buf, SP_HELLO_LEN, &hello2), 0);
    CHECK(hello.version == hello2.version && hello.slot == hello2.slot &&
          hello.reset_reason == hello2.reset_reason && hello.boot_count == hello2.boot_count &&
          hello.security_counter == hello2.security_counter);
    CHECK_EQ(sp_hello_unpack(buf, SP_HELLO_LEN - 1, &hello2), -1);

    CHECK_EQ(sp_offer_pack(&offer, buf), SP_OFFER_LEN);
    CHECK_EQ(buf[2], 3); /* security_counter low byte */
    CHECK_EQ(sp_offer_unpack(buf, SP_OFFER_LEN, &offer2), 0);
    CHECK(offer.version == offer2.version && offer.security_counter == offer2.security_counter &&
          offer.size == offer2.size && offer.slot == offer2.slot && offer.image_id == offer2.image_id);

    CHECK_EQ(sp_get_pack(&get, buf), SP_GET_LEN);
    CHECK_EQ(sp_get_unpack(buf, SP_GET_LEN, &get2), 0);
    CHECK(get.image_id == get2.image_id && get.offset == get2.offset &&
          get.max_bytes == get2.max_bytes);

    CHECK_EQ(sp_data_pack(5, 0x10, data_in, sizeof(data_in), buf), SP_DATA_HDR_LEN + 4);
    CHECK_EQ(sp_data_unpack(buf, SP_DATA_HDR_LEN + 4, &image_id, &offset, &data), 4);
    CHECK_EQ(image_id, 5);
    CHECK_EQ(offset, 0x10);
    CHECK(memcmp(data, data_in, 4) == 0);
    CHECK_EQ(sp_data_unpack(buf, SP_DATA_HDR_LEN - 1, &image_id, &offset, &data), -1);
    CHECK_EQ(sp_data_unpack(buf, SP_DATA_MAX_LEN + 1, &image_id, &offset, &data), -1);

    CHECK_EQ(sp_result_pack(&res, buf), SP_RESULT_LEN);
    CHECK_EQ(sp_result_unpack(buf, SP_RESULT_LEN, &res2), 0);
    CHECK(res.image_id == res2.image_id && res.code == res2.code);

    CHECK_EQ(sp_confirmed_pack(&conf, buf), SP_CONFIRMED_LEN);
    CHECK_EQ(sp_confirmed_unpack(buf, SP_CONFIRMED_LEN, &conf2), 0);
    CHECK(conf.version == conf2.version && conf.slot == conf2.slot &&
          conf.image_id == conf2.image_id);

    CHECK(sp_payload_len_ok(SP_T_STATUS, 0));
    CHECK(!sp_payload_len_ok(SP_T_STATUS, 1));
    CHECK(sp_payload_len_ok(SP_T_DATA, SP_DATA_HDR_LEN));
    CHECK(sp_payload_len_ok(SP_T_DATA, SP_DATA_MAX_LEN));
    CHECK(!sp_payload_len_ok(SP_T_DATA, SP_DATA_MAX_LEN + 1));
    CHECK(!sp_payload_len_ok(0x99, 0));
    PASS();
}

static void make_image(uint8_t slot, uint32_t version, uint32_t counter, size_t payload_len)
{
    struct sp_image_header h;
    uint8_t payload[4096];

    for (size_t i = 0; i < payload_len; i++) {
        payload[i] = (uint8_t)(i * 13u + slot * 7u + version);
    }
    h.magic = SP_IMAGE_MAGIC;
    h.header_version = SP_HEADER_VERSION;
    h.image_version = version;
    h.security_counter = counter;
    h.load_address = sp_slot_base(slot) + SP_PAYLOAD_OFFSET;
    h.payload_size = (uint32_t)payload_len;
    h.target_slot = slot;
    h.flags = SP_FLAG_REQUIRES_CONFIRM;
    memset(h.sha256, 0, sizeof(h.sha256));
    memset(h.signature, 0x5A, sizeof(h.signature));
    h.vector_offset = SP_VECTOR_OFFSET;
    h.vector_count = SP_VECTOR_COUNT;
    sp_header_pack(&h, header_buf);
    CHECK_EQ(header_buf[0x80], 0x00); /* vector_count 98 << 16 | 0x400 */
    CHECK_EQ(header_buf[0x81], 0x04);
    CHECK_EQ(header_buf[0x82], 98);
    CHECK_EQ(header_buf[0x83], 0x00);
    sp_image_hash(header_buf, payload, payload_len, h.sha256);
    sp_header_pack(&h, header_buf);
    memcpy(image_buf, header_buf, SP_HEADER_SIZE);
    memcpy(image_buf + SP_HEADER_SIZE, payload, payload_len);
}

static void test_image_check_and_errors(void)
{
    struct sp_image_header h;

    make_image(SP_SLOT_A, 0x00020001u, 2, 300);
    CHECK_EQ(sp_image_check(image_buf, SP_HEADER_SIZE + 300, SP_SLOT_A), SP_IMAGE_OK);
    CHECK_EQ(sp_image_check(image_buf, SP_HEADER_SIZE + 300, SP_SLOT_B), SP_IMAGE_ERR_SLOT);
    CHECK_EQ(sp_header_parse(image_buf, SP_HEADER_SIZE, &h), 0);
    CHECK_EQ(h.image_version, 0x00020001u);
    CHECK_EQ(h.payload_size, 300);
    CHECK_EQ(h.vector_count, SP_VECTOR_COUNT);

    /* the hash covers header[0..0x1F], so the flags at 0x1C are covered, the vector word at 0x80
     * is not */
    image_buf[0x1C] ^= 0x02;
    CHECK_EQ(sp_image_check(image_buf, SP_HEADER_SIZE + 300, SP_SLOT_A), SP_IMAGE_ERR_HASH);
    image_buf[0x1C] ^= 0x02;
    image_buf[0x80] ^= 0x04;
    CHECK_EQ(sp_image_check(image_buf, SP_HEADER_SIZE + 300, SP_SLOT_A), SP_IMAGE_ERR_VECTOR);
    image_buf[0x80] ^= 0x04;
    image_buf[SP_HEADER_SIZE + 10] ^= 0x01;
    CHECK_EQ(sp_image_check(image_buf, SP_HEADER_SIZE + 300, SP_SLOT_A), SP_IMAGE_ERR_HASH);
    image_buf[SP_HEADER_SIZE + 10] ^= 0x01;
    CHECK_EQ(sp_image_check(image_buf, SP_HEADER_SIZE + 299, SP_SLOT_A), SP_IMAGE_ERR_SIZE);

    make_image(SP_SLOT_B, 0x00010000u, 1, 64);
    CHECK_EQ(sp_image_check(image_buf, SP_HEADER_SIZE + 64, SP_SLOT_B), SP_IMAGE_OK);
    image_buf[0x00] ^= 0x01;
    CHECK_EQ(sp_image_check(image_buf, SP_HEADER_SIZE + 64, SP_SLOT_B), SP_IMAGE_ERR_MAGIC);

    CHECK_EQ(sp_image_check(image_buf, SP_HEADER_SIZE - 1, SP_SLOT_B), SP_IMAGE_ERR_SIZE);
    PASS();
}

static void test_journal_roundtrip_and_newest(void)
{
    struct sp_journal_record r = {.magic = SP_JOURNAL_MAGIC, .generation = 7,
                                  .active_slot = SP_SLOT_A, .pending_slot = SP_SLOT_B,
                                  .trial = 1, .attempts = 2, .security_counter = 2,
                                  .ota_image_id = 0x42, .ota_progress = 0x8000};
    struct sp_journal_record back;
    int idx;

    sp_journal_pack(&r, page_buf);
    CHECK_EQ(sp_journal_unpack(page_buf, SP_JOURNAL_RECORD_SIZE, &back), 0);
    CHECK_EQ(back.generation, 7);
    CHECK_EQ(back.ota_progress, 0x8000);
    CHECK_EQ(back.crc32, sp_crc32(page_buf, 0x18));
    CHECK(sp_journal_valid(page_buf, SP_JOURNAL_RECORD_SIZE));
    page_buf[5] ^= 0x01; /* tear a body byte: CRC fails */
    CHECK(!sp_journal_valid(page_buf, SP_JOURNAL_RECORD_SIZE));

    memset(page_buf, 0xFF, sizeof(page_buf));
    for (int k = 0; k < 3; k++) {
        struct sp_journal_record rec = {.magic = SP_JOURNAL_MAGIC, .generation = (uint32_t)(k + 1),
                                        .active_slot = SP_SLOT_A, .security_counter = (uint32_t)k};
        sp_journal_pack(&rec, &page_buf[k * SP_JOURNAL_RECORD_SIZE]);
    }
    /* torn record at slot 3 with a higher generation: the last word never arrived, ignored */
    r.magic = SP_JOURNAL_MAGIC;
    r.generation = 99;
    sp_journal_pack(&r, &page_buf[3 * SP_JOURNAL_RECORD_SIZE]);
    memset(&page_buf[3 * SP_JOURNAL_RECORD_SIZE], 0xFF, 4); /* the magic word never arrived */
    CHECK(!sp_journal_valid(&page_buf[3 * SP_JOURNAL_RECORD_SIZE], SP_JOURNAL_RECORD_SIZE));
    idx = sp_journal_newest(page_buf, sizeof(page_buf));
    CHECK_EQ(idx, 2);
    memset(page_buf, 0xFF, sizeof(page_buf));
    CHECK_EQ(sp_journal_newest(page_buf, sizeof(page_buf)), -1);
    PASS();
}

int main(int argc, char **argv)
{
    static const struct {
        const char *name;
        void (*fn)(void);
    } tests[] = {
        {"crc32_check_value", test_crc32_check_value},
        {"sha256_fips_vectors", test_sha256_fips_vectors},
        {"frame_build_and_little_endian_layout", test_frame_build_and_little_endian_layout},
        {"frame_parser_delivers_and_counts", test_frame_parser_delivers_and_counts},
        {"frame_parser_resyncs_to_second_frame", test_frame_parser_resyncs_to_second_frame},
        {"frame_len_error", test_frame_len_error},
        {"payload_roundtrips", test_payload_roundtrips},
        {"image_check_and_errors", test_image_check_and_errors},
        {"journal_roundtrip_and_newest", test_journal_roundtrip_and_newest},
    };
    int run = 0;
    const char *filter = argc > 1 ? argv[1] : NULL;

    for (size_t i = 0; i < sizeof(tests) / sizeof(tests[0]); i++) {
        if (filter != NULL && strstr(tests[i].name, filter) == NULL) {
            continue;
        }
        current = tests[i].name;
        tests[i].fn();
        run++;
    }
    printf("%d tests, %d failed\n", run, failures);
    return failures == 0 ? 0 : 1;
}
