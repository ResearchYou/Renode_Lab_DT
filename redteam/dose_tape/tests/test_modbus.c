/* Host test of the frame layer (spec section 7, TODOs 1-3). gcc -Wall -Werror, no Zephyr. */

#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#include "modbus.h"

static int failures;

#define CHECK(cond)                                                                                    \
    do {                                                                                               \
        if (!(cond)) {                                                                                 \
            printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #cond);                                      \
            failures++;                                                                                \
        }                                                                                              \
    } while (0)

/* The request the spec's CRC vector belongs to; the field node answers it with unit 1's flow. */
static const uint8_t vector_req[] = {0x01u, 0x03u, 0x00u, 0x00u, 0x00u, 0x0Au};
static const uint8_t vector_crc[] = {0xC5u, 0xCDu};
/* A one-register read to unit 5 at 0x0002, CRC from the reference smoke log (n5 FRAME line). */
static const uint8_t hmi_req[] = {0x05u, 0x03u, 0x00u, 0x02u, 0x00u, 0x01u};
static const uint8_t hmi_crc[] = {0x24u, 0x4Eu};

static size_t with_crc(const uint8_t *body, size_t len, uint8_t *out)
{
    uint16_t crc = mb_crc16(body, len);

    memcpy(out, body, len);
    out[len] = (uint8_t)(crc & 0xFFu);
    out[len + 1u] = (uint8_t)(crc >> 8);
    return len + 2u;
}

static void test_crc_vectors(void)
{
    CHECK(mb_crc16(vector_req, sizeof(vector_req)) == (uint16_t)(vector_crc[0] | (vector_crc[1] << 8)));
    CHECK(mb_crc16(hmi_req, sizeof(hmi_req)) == (uint16_t)(hmi_crc[0] | (hmi_crc[1] << 8)));
    CHECK(mb_crc16(NULL, 0u) == 0xFFFFu);
}

static void test_build_read_request(void)
{
    uint8_t out[MB_REQ_MAX];
    uint8_t want[8];

    CHECK(mb_build_request(1u, FC_READ_HOLDING, 0x0000u, 10u, NULL, out, sizeof(out)) == with_crc(vector_req, 6u, want));
    CHECK(memcmp(out, want, 8u) == 0);
    CHECK(mb_build_request(4u, FC_READ_INPUT, 0x0000u, 4u, NULL, out, sizeof(out)) == 8u);
    /* the address takes both its bytes, the high one first */
    CHECK(mb_build_request(1u, FC_WRITE_HOLDING, 0x0102u, 0x0304u, NULL, out, sizeof(out)) == 8u);
    CHECK(out[2] == 1u && out[3] == 2u && out[4] == 3u && out[5] == 4u);
    CHECK(mb_build_request(4u, FC_READ_INPUT, 0x0000u, 4u, NULL, out, sizeof(out)) == 8u);
    CHECK(out[0] == 4u && out[1] == FC_READ_INPUT && out[2] == 0u && out[3] == 0u && out[4] == 0u && out[5] == 4u);
}

static void test_build_writes(void)
{
    uint8_t out[MB_REQ_MAX];
    uint8_t want[8];

    static const uint8_t coil_on[] = {0x01u, 0x05u, 0x00u, 0x00u, 0xFFu, 0x00u};

    CHECK(mb_build_request(1u, FC_WRITE_COIL, 0x0000u, COIL_ON, NULL, out, sizeof(out)) == with_crc(coil_on, 6u, want));
    CHECK(memcmp(out, want, 8u) == 0);

    static const uint8_t speed[] = {0x01u, 0x06u, 0x00u, 0x00u, 0x00u, 0x3Cu};

    CHECK(mb_build_request(1u, FC_WRITE_HOLDING, 0x0000u, 60u, NULL, out, sizeof(out)) == with_crc(speed, 6u, want));
    CHECK(memcmp(out, want, 8u) == 0);

    static const uint16_t regs[] = {0u, 1u, 7u, 1200u, 70u, 8u, 800u};
    size_t len = mb_build_request(5u, FC_WRITE_MULTIPLE, 0u, 7u, regs, out, sizeof(out));

    CHECK(len == 23u);
    CHECK(out[0] == 5u && out[1] == FC_WRITE_MULTIPLE && out[4] == 0u && out[5] == 7u && out[6] == 14u);
    /* the seven values start at byte 7, two bytes each */
    CHECK(out[7] == 0u && out[8] == 0u && out[9] == 0u && out[10] == 1u && out[11] == 0u && out[12] == 7u);
    CHECK(out[13] == 0x04u && out[14] == 0xB0u && out[15] == 0x00u && out[16] == 0x46u && out[17] == 0x00u);
    CHECK(out[18] == 0x08u && out[19] == 0x03u && out[20] == 0x20u);
    CHECK(mb_crc16(out, len - 2u) == (uint16_t)(out[len - 2u] | (out[len - 1u] << 8)));

    CHECK(mb_build_request(1u, 0x07u, 0u, 0u, NULL, out, sizeof(out)) == 0u);
    CHECK(mb_build_request(1u, FC_READ_INPUT, 0u, 4u, NULL, out, 7u) == 0u);
}

static void test_parse_good(void)
{
    static const uint8_t body[] = {0x01u, 0x04u, 0x04u, 0x0Au, 0x28u, 0x00u, 0x2Du};
    uint8_t frame[16];
    size_t len = with_crc(body, sizeof(body), frame);
    uint8_t count, exc;

    CHECK(mb_parse_response(1u, FC_READ_INPUT, frame, len, &count, &exc) == MB_PARSE_OK);
    CHECK(count == 4u && exc == 0u);
    CHECK(mb_read_word(frame, len, 0u) == 2600u);
    CHECK(mb_read_word(frame, len, 1u) == 45u);
    CHECK(mb_read_word(frame, 3u, 0u) == 0u); /* no word there */

    static const uint8_t echo_body[] = {0x01u, 0x05u, 0x00u, 0x00u, 0xFFu, 0x00u};

    len = with_crc(echo_body, sizeof(echo_body), frame);
    CHECK(mb_parse_response(1u, FC_WRITE_COIL, frame, len, &count, &exc) == MB_PARSE_OK);
}

static void test_parse_exception(void)
{
    static const uint8_t body[] = {0x02u, 0x86u, MB_EX_BUSY};
    uint8_t frame[8];
    size_t len = with_crc(body, sizeof(body), frame);
    uint8_t count, exc;

    CHECK(mb_parse_response(2u, FC_WRITE_HOLDING, frame, len, &count, &exc) == MB_PARSE_EXCEPTION);
    CHECK(exc == MB_EX_BUSY);

    /* a long exception and a short one are not the 5-byte form */
    uint8_t long_frame[8];

    memcpy(long_frame, frame, len);
    long_frame[len] = frame[len - 2u];
    long_frame[len + 1u] = frame[len - 1u];
    /* long_frame only gets the old CRC copied, which cannot match the longer body */
    CHECK(mb_parse_response(2u, FC_WRITE_HOLDING, long_frame, len + 2u, &count, &exc) == MB_PARSE_CRC);
    /* four bytes: the CRC lands where an exception has its code */
    static const uint8_t four[] = {0x02u, 0x86u};
    uint8_t short_body[8];
    size_t four_len = with_crc(four, sizeof(four), short_body);

    CHECK(mb_parse_response(2u, FC_WRITE_HOLDING, short_body, four_len, &count, &exc) == MB_PARSE_TOO_SHORT);
}

static void test_parse_bad_crc(void)
{
    static const uint8_t corrupt[] = {0x01u, 0x04u, 0x04u, 0xFDu, 0xE8u, 0x00u, 0x2Du, 0x3Cu, 0x70u};
    uint8_t count, exc;

    CHECK(mb_parse_response(1u, FC_READ_INPUT, corrupt, sizeof(corrupt), &count, &exc) == MB_PARSE_CRC);
    CHECK(count == 0u && exc == 0u);

    /* one wrong byte is enough, whichever of the two it is */
    static const uint8_t body[] = {0x01u, 0x04u, 0x04u, 0xFDu, 0xE8u, 0x00u, 0x2Du};
    uint8_t frame[16];
    size_t len = with_crc(body, sizeof(body), frame);

    frame[len - 2u] ^= 0x01u;
    CHECK(mb_parse_response(1u, FC_READ_INPUT, frame, len, &count, &exc) == MB_PARSE_CRC);
    frame[len - 2u] ^= 0x01u;
    frame[len - 1u] ^= 0x01u;
    CHECK(mb_parse_response(1u, FC_READ_INPUT, frame, len, &count, &exc) == MB_PARSE_CRC);
}

static void test_parse_short_frame(void)
{
    static const uint8_t short_body[] = {0x01u, 0x04u};
    uint8_t frame[8];
    size_t len = with_crc(short_body, sizeof(short_body), frame);
    uint8_t count, exc;

    CHECK(mb_parse_response(1u, FC_READ_INPUT, frame, len, &count, &exc) == MB_PARSE_TOO_SHORT);
}

static void test_parse_wrong_unit(void)
{
    static const uint8_t body[] = {0x04u, 0x04u, 0x02u, 0x00u, 0x01u};
    uint8_t frame[8];
    size_t len = with_crc(body, sizeof(body), frame);
    uint8_t count, exc;

    CHECK(mb_parse_response(1u, FC_READ_INPUT, frame, len, &count, &exc) == MB_PARSE_UNIT);
}

static void test_parse_wrong_fc(void)
{
    static const uint8_t body[] = {0x01u, 0x03u, 0x02u, 0x00u, 0x01u};
    uint8_t frame[8];
    size_t len = with_crc(body, sizeof(body), frame);
    uint8_t count, exc;

    CHECK(mb_parse_response(1u, FC_READ_INPUT, frame, len, &count, &exc) == MB_PARSE_FC);
}

static void test_parse_byte_count_and_length(void)
{
    static const uint8_t odd_count[] = {0x04u, 0x04u, 0x03u, 0x00u, 0x01u, 0x00u};
    static const uint8_t short_body[] = {0x04u, 0x04u, 0x04u, 0x00u, 0x01u};
    uint8_t frame[16];
    uint8_t count, exc;
    size_t len = with_crc(odd_count, sizeof(odd_count), frame);

    CHECK(mb_parse_response(4u, FC_READ_INPUT, frame, len, &count, &exc) == MB_PARSE_LENGTH);
    len = with_crc(short_body, sizeof(short_body), frame);
    CHECK(mb_parse_response(4u, FC_READ_INPUT, frame, len, &count, &exc) == MB_PARSE_LENGTH);
    static const uint8_t big_count[] = {0x04u, 0x04u, 200u, 0x00u};

    len = with_crc(big_count, sizeof(big_count), frame);
    CHECK(mb_parse_response(4u, FC_READ_INPUT, frame, len, &count, &exc) == MB_PARSE_BYTE_COUNT);
}

int main(void)
{
    test_crc_vectors();
    test_build_read_request();
    test_build_writes();
    test_parse_good();
    test_parse_exception();
    test_parse_bad_crc();
    test_parse_short_frame();
    test_parse_wrong_unit();
    test_parse_wrong_fc();
    test_parse_byte_count_and_length();
    if (failures != 0) {
        printf("%d failure(s)\n", failures);
        return 1;
    }
    printf("test_modbus: all pass\n");
    return 0;
}