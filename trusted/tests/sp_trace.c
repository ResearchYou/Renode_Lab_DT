/* Trace printer for tests/test_equivalence.py.
 *
 * usage: ./sp_trace
 * Prints the same fixed vectors through the C library; sp_ref.py must reproduce it line for line.
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../common/sp_crc32.h"
#include "../common/sp_frame.h"
#include "../common/sp_image.h"
#include "../common/sp_journal.h"
#include "../common/sp_sha256.h"

static void print_hex(const uint8_t *buf, size_t len)
{
    for (size_t i = 0; i < len; i++) {
        printf("%02x", buf[i]);
    }
}

static void print_bytes_line(const char *name, const uint8_t *buf, size_t len)
{
    printf("%s ", name);
    print_hex(buf, len);
    printf("\n");
}

static void frame_payload_bytes(void)
{
    uint8_t buf[SP_DATA_MAX_LEN];
    uint8_t data[8] = {0x10, 0x20, 0x30, 0x40, 0x50, 0x60, 0x70, 0x80};
    size_t n;

    struct sp_hello hello = {.version = 0x0201, .slot = SP_SLOT_B, .reset_reason = 0x0C,
                             .boot_count = 0x1234, .security_counter = 0xDEADBEEFu};
    struct sp_offer offer = {.version = 0x0201, .security_counter = 0x00000002u,
                             .size = 0x0000F000u, .slot = SP_SLOT_A, .image_id = 0x5A};
    struct sp_get get = {.image_id = 0x5A, .offset = 0x00000400u, .max_bytes = 512};
    struct sp_result result = {.image_id = 0x5A, .code = SP_RESULT_BAD_SIGNATURE};
    struct sp_confirmed confirmed = {.version = 0x0201, .slot = SP_SLOT_A, .image_id = 0x5A};

    n = sp_hello_pack(&hello, buf);
    print_bytes_line("payload 01", buf, n);
    n = sp_offer_pack(&offer, buf);
    print_bytes_line("payload 02", buf, n);
    n = sp_get_pack(&get, buf);
    print_bytes_line("payload 03", buf, n);
    n = sp_data_pack(0x5A, 0x00000400u, data, sizeof(data), buf);
    print_bytes_line("payload 04", buf, n);
    n = sp_result_pack(&result, buf);
    print_bytes_line("payload 05", buf, n);
    n = sp_confirmed_pack(&confirmed, buf);
    print_bytes_line("payload 06", buf, n);
}

static void print_parse_result(const char *name, struct sp_parser *p, const uint8_t *bytes,
                               size_t len)
{
    struct sp_frame f;
    int got = 0;

    for (size_t i = 0; i < len; i++) {
        struct sp_frame frame;

        if (sp_parser_feed(p, bytes[i], &frame)) {
            got++;
            f = frame;
        }
    }
    if (got == 1) {
        printf("%s ok %u %u %02x %02x %u ", name, f.dst, f.src, f.type, f.seq, (unsigned)f.len);
        print_hex(f.payload, f.len);
    } else {
        printf("%s got %d", name, got);
    }
    printf(" crc=%u len=%u sync=%u\n", p->crc_errors, p->len_errors, p->sync_skips);
}

static void frame_parse_lines(void)
{
    uint8_t hello_buf[SP_HELLO_LEN];
    uint8_t offer_buf[SP_OFFER_LEN];
    uint8_t buf[SP_MAX_FRAME * 2];
    struct sp_frame f;
    struct sp_parser p;

    struct sp_hello hello = {.version = 0x0201, .slot = SP_SLOT_B, .reset_reason = 0x0C,
                             .boot_count = 0x1234, .security_counter = 0xDEADBEEFu};
    struct sp_offer offer = {.version = 0x0201, .security_counter = 0x00000002u,
                             .size = 0x0000F000u, .slot = SP_SLOT_A, .image_id = 0x5A};
    size_t hl = sp_hello_pack(&hello, hello_buf);
    size_t ol = sp_offer_pack(&offer, offer_buf);
    size_t good = sp_frame_build(SP_ADDR_GATEWAY, SP_ADDR_STATION_MIN, SP_T_HELLO, 7, hello_buf, hl,
                                 buf, sizeof(buf));
    size_t offer_frame = sp_frame_build(SP_ADDR_STATION_MIN, SP_ADDR_GATEWAY, SP_T_OFFER, 9, offer_buf,
                                        ol, buf + good, sizeof(buf) - good);

    /* good */
    sp_parser_init(&p);
    print_parse_result("parse good", &p, buf, good);

    /* bad CRC: flip the last byte */
    uint8_t bad[SP_MAX_FRAME];
    memcpy(bad, buf, good);
    bad[good - 1] ^= 0x01u;
    sp_parser_init(&p);
    print_parse_result("parse badcrc", &p, bad, good);

    /* a bad frame followed by a good one: the rescan finds the good frame */
    {
        struct sp_parser p2;
        int got = 0;
        uint8_t stream[SP_MAX_FRAME * 2];
        uint8_t badframe[SP_MAX_FRAME];
        size_t total = 0;
        memcpy(badframe, buf, good);
        badframe[good - 1] ^= 0x01u;
        memcpy(stream, badframe, good);
        total = good;
        memcpy(stream + total, buf + good, offer_frame);
        total += offer_frame;
        sp_parser_init(&p2);
        printf("parse split");
        for (size_t i = 0; i < total; i++) {
            if (sp_parser_feed(&p2, stream[i], &f)) {
                got++;
                printf(" [%d:%02x seq=%u len=%zu]", got, f.type, f.seq, f.len);
            }
        }
        printf(" got=%d crc=%u len=%u sync=%u\n", got, p2.crc_errors, p2.len_errors, p2.sync_skips);
    }
    /* a frame split across two feeds, back to back */
    {
        struct sp_parser p3;
        struct sp_frame fr;
        size_t i;
        int ok = 0;

        sp_parser_init(&p3);
        for (i = 0; i < good; i++) {
            if (sp_parser_feed(&p3, buf[i], &fr)) {
                ok = 1;
            }
        }
        printf("parse split2 %02x %u %zu crc=%u sync=%u\n", fr.type, fr.seq, fr.len, p3.crc_errors,
               p3.sync_skips);
        (void)ok;
    }

    /* oversized length: len_errors, resync to nothing */
    {
        uint8_t over[SP_OVERHEAD] = {SP_SYNC, 0x01, 0x02, SP_T_GET, 0x00, 0x00, 0x00, 0, 0, 0, 0};
        over[5] = (uint8_t)((SP_MAX_PAYLOAD + 1u) & 0xFF);
        over[6] = (uint8_t)((SP_MAX_PAYLOAD + 1u) >> 8);
        sp_parser_init(&p);
        print_parse_result("parse len", &p, over, sizeof(over));
    }
    (void)f;
}

static void sha_lines(void)
{
    uint8_t digest[SP_SHA256_LEN];
    const uint8_t abc[] = "abc";
    const uint8_t check[] = "123456789";

    sp_sha256(abc, 3, digest);
    printf("sha256 abc ");
    print_hex(digest, sizeof(digest));
    printf("\n");
    sp_sha256(check, 9, digest);
    printf("sha256 123456789 ");
    print_hex(digest, sizeof(digest));
    printf("\n");
}

static void image_lines(void)
{
    static uint8_t image[SP_HEADER_SIZE + 128];
    static uint8_t header[SP_HEADER_SIZE];
    struct sp_image_header h;
    uint8_t payload[128];

    for (size_t i = 0; i < sizeof(payload); i++) {
        payload[i] = (uint8_t)(i * 7u + 3u);
    }
    h.magic = SP_IMAGE_MAGIC;
    h.header_version = SP_HEADER_VERSION;
    h.image_version = 0x00020001u;
    h.security_counter = 2;
    h.load_address = SP_SLOT_A_BASE + SP_PAYLOAD_OFFSET;
    h.payload_size = sizeof(payload);
    h.target_slot = SP_SLOT_A;
    h.flags = SP_FLAG_REQUIRES_CONFIRM;
    memset(h.sha256, 0, sizeof(h.sha256));
    memset(h.signature, 0xA5, sizeof(h.signature));
    h.vector_offset = SP_VECTOR_OFFSET;
    h.vector_count = SP_VECTOR_COUNT;
    sp_header_pack(&h, header);
    sp_image_hash(header, payload, sizeof(payload), h.sha256);
    sp_header_pack(&h, header);
    memcpy(image, header, SP_HEADER_SIZE);
    memcpy(image + SP_HEADER_SIZE, payload, sizeof(payload));
    printf("header ");
    print_hex(header, SP_HEADER_SIZE);
    printf("\n");
    printf("image check A %d B %d\n", sp_image_check(image, sizeof(image), SP_SLOT_A),
           sp_image_check(image, sizeof(image), SP_SLOT_B));
    image[SP_HEADER_SIZE + 5] ^= 0xFFu;
    printf("image check tampered %d\n", sp_image_check(image, sizeof(image), SP_SLOT_A));
    image[SP_HEADER_SIZE + 5] ^= 0xFFu;
    printf("image check short %d\n", sp_image_check(image, sizeof(image) - 1, SP_SLOT_A));
    image[0x1C] ^= 0x02u;
    printf("image check flags hashed %d\n", sp_image_check(image, sizeof(image), SP_SLOT_A));
    image[0x1C] ^= 0x02u;
    image[0x80] ^= 0x04u;
    printf("image check vector word %d\n", sp_image_check(image, sizeof(image), SP_SLOT_A));
    image[0x80] ^= 0x04u;
}

static void journal_lines(void)
{
    static uint8_t page[SP_JOURNAL_PAGE_SIZE];
    struct sp_journal_record r;
    int idx;

    memset(page, 0xFF, sizeof(page));
    for (int k = 0; k < 3; k++) {
        r.magic = SP_JOURNAL_MAGIC;
        r.generation = (uint32_t)(k + 1);
        r.active_slot = SP_SLOT_A;
        r.pending_slot = SP_SLOT_B;
        r.trial = (uint8_t)(k == 2);
        r.attempts = (uint8_t)k;
        r.security_counter = (uint32_t)(k + 1);
        r.ota_image_id = (uint8_t)(0x40 + k);
        r.ota_progress = (uint32_t)(k * 1024);
        sp_journal_pack(&r, &page[k * SP_JOURNAL_RECORD_SIZE]);
        printf("journal %d ", k);
        print_hex(&page[k * SP_JOURNAL_RECORD_SIZE], SP_JOURNAL_RECORD_SIZE);
        printf("\n");
    }
    /* torn record: the first word (magic) never arrived, the rest of the record is there */
    memset(&page[3 * SP_JOURNAL_RECORD_SIZE], 0xFF, SP_JOURNAL_RECORD_SIZE);
    r.magic = SP_JOURNAL_MAGIC;
    r.generation = 99;
    sp_journal_pack(&r, &page[3 * SP_JOURNAL_RECORD_SIZE]);
    memset(&page[3 * SP_JOURNAL_RECORD_SIZE], 0xFF, 4);
    idx = sp_journal_newest(page, sizeof(page));
    printf("journal newest %d valid=%d\n", idx,
           idx >= 0 ? sp_journal_valid(&page[idx * SP_JOURNAL_RECORD_SIZE], SP_JOURNAL_RECORD_SIZE) : 0);
    printf("journal torn valid %d\n",
           sp_journal_valid(&page[3 * SP_JOURNAL_RECORD_SIZE], SP_JOURNAL_RECORD_SIZE));
}

int main(void)
{
    const uint8_t check[] = "123456789";

    printf("crc %08x\n", sp_crc32(check, 9));
    printf("crc empty %08x\n", sp_crc32(check, 0));
    frame_payload_bytes();
    frame_parse_lines();
    sha_lines();
    image_lines();
    journal_lines();
    return 0;
}