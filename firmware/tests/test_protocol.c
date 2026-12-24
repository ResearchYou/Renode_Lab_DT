#include <inttypes.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "ghost_protocol.h"

static int failures;

/* Known answers for key 00..0f over the message 00, 01, 02, ... */
static const uint64_t siphash24_vectors[64] = {
    UINT64_C(0x726fdb47dd0e0e31), UINT64_C(0x74f839c593dc67fd),
    UINT64_C(0x0d6c8009d9a94f5a), UINT64_C(0x85676696d7fb7e2d),
    UINT64_C(0xcf2794e0277187b7), UINT64_C(0x18765564cd99a68d),
    UINT64_C(0xcbc9466e58fee3ce), UINT64_C(0xab0200f58b01d137),
    UINT64_C(0x93f5f5799a932462), UINT64_C(0x9e0082df0ba9e4b0),
    UINT64_C(0x7a5dbbc594ddb9f3), UINT64_C(0xf4b32f46226bada7),
    UINT64_C(0x751e8fbc860ee5fb), UINT64_C(0x14ea5627c0843d90),
    UINT64_C(0xf723ca908e7af2ee), UINT64_C(0xa129ca6149be45e5),
    UINT64_C(0x3f2acc7f57c29bdb), UINT64_C(0x699ae9f52cbe4794),
    UINT64_C(0x4bc1b3f0968dd39c), UINT64_C(0xbb6dc91da77961bd),
    UINT64_C(0xbed65cf21aa2ee98), UINT64_C(0xd0f2cbb02e3b67c7),
    UINT64_C(0x93536795e3a33e88), UINT64_C(0xa80c038ccd5ccec8),
    UINT64_C(0xb8ad50c6f649af94), UINT64_C(0xbce192de8a85b8ea),
    UINT64_C(0x17d835b85bbb15f3), UINT64_C(0x2f2e6163076bcfad),
    UINT64_C(0xde4daaaca71dc9a5), UINT64_C(0xa6a2506687956571),
    UINT64_C(0xad87a3535c49ef28), UINT64_C(0x32d892fad841c342),
    UINT64_C(0x7127512f72f27cce), UINT64_C(0xa7f32346f95978e3),
    UINT64_C(0x12e0b01abb051238), UINT64_C(0x15e034d40fa197ae),
    UINT64_C(0x314dffbe0815a3b4), UINT64_C(0x027990f029623981),
    UINT64_C(0xcadcd4e59ef40c4d), UINT64_C(0x9abfd8766a33735c),
    UINT64_C(0x0e3ea96b5304a7d0), UINT64_C(0xad0c42d6fc585992),
    UINT64_C(0x187306c89bc215a9), UINT64_C(0xd4a60abcf3792b95),
    UINT64_C(0xf935451de4f21df2), UINT64_C(0xa9538f0419755787),
    UINT64_C(0xdb9acddff56ca510), UINT64_C(0xd06c98cd5c0975eb),
    UINT64_C(0xe612a3cb9ecba951), UINT64_C(0xc766e62cfcadaf96),
    UINT64_C(0xee64435a9752fe72), UINT64_C(0xa192d576b245165a),
    UINT64_C(0x0a8787bf8ecb74b2), UINT64_C(0x81b3e73d20b49b6f),
    UINT64_C(0x7fa8220ba3b2ecea), UINT64_C(0x245731c13ca42499),
    UINT64_C(0xb78dbfaf3a8d83bd), UINT64_C(0xea1ad565322a1a0b),
    UINT64_C(0x60e61c23a3795013), UINT64_C(0x6606d7e446282b93),
    UINT64_C(0x6ca4ecb15c5f91e1), UINT64_C(0x9f626da15c9625f3),
    UINT64_C(0xe51b38608ef25f57), UINT64_C(0x958a324ceb064572),
};

/* The worked 28-byte packet from problem.md: fixture seed 0x0123456789abcdef,
 * sector 7, epoch 41, flags GHOST_FLAG_DISTRESS. */
static const uint8_t payload_vector[GHOST_PAYLOAD_SIZE] = {
    0x0d, 0xf0, 0x03, 0x01, 0x29, 0x00, 0x00, 0x00,
    0x07, 0x00, 0x00, 0x00, 0xd2, 0xb4, 0xd1, 0x35,
    0xac, 0xc4, 0xfa, 0xfa, 0x90, 0xb8, 0x08, 0xd5,
    0x21, 0xf7, 0x6c, 0xa7,
};

static const uint8_t epoch16_key[16] = {
    0x2f, 0x2d, 0x37, 0x62, 0x77, 0xc7, 0x12, 0x83,
    0xd3, 0x8c, 0x7c, 0x5b, 0xf0, 0xed, 0x5f, 0x11,
};

/* The worked 40-byte record from problem.md, byte for byte. */
static const uint8_t worked_record[40] = {
    0x52, 0x54, 0x53, 0x47, 0x01, 0x00, 0x00, 0x00, 0x10, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x2f, 0x2d, 0x37, 0x62, 0x77, 0xc7,
    0x12, 0x83, 0xd3, 0x8c, 0x7c, 0x5b, 0xf0, 0xed, 0x5f, 0x11, 0x3d,
    0xda, 0x2e, 0x28, 0xed, 0x17, 0x11, 0xc0,
};

/* Pass/fail counts per area, printed as "Suite summary by area:" at the end. */
#define MAX_AREAS 8
static struct {
    const char *name;
    int passed;
    int failed;
} areas_seen[MAX_AREAS];
static int area_count;

struct fake_flash {
    uint8_t bytes[GHOST_JOURNAL_SIZE];
    uint32_t writes;
    uint32_t erases;
    uint32_t fail_write;       /* write number that is cut; 0 for none */
    uint32_t body_writes;      /* 36-byte record bodies */
    uint32_t commit_writes;    /* 4-byte commit words */
    uint32_t last_body_offset; /* slot of the newest body write */
    uint32_t cut_after_write;  /* cut the next body write, then disarm on reboot */
    uint32_t cut_prefix_bytes; /* bytes of the cut body that reached flash */
    uint32_t erase_offsets[4]; /* page offset of each erase call */
};

#define JOURNAL_MAGIC UINT32_C(0x47535452)
#define JOURNAL_COMMIT UINT32_C(0xC01117ED)
#define JOURNAL_RECORD_SIZE 40u
#define JOURNAL_RECORDS_PER_PAGE \
    (GHOST_JOURNAL_PAGE_SIZE / JOURNAL_RECORD_SIZE)
#define DUMP_HEAD_SLOTS 3u
#define DUMP_TAIL_SLOTS 5u

static char g_trace[320];   /* first fixture error in the current test */
static char g_note[400];    /* injected power cut, if any */
static bool g_trace_shown;
static const struct fake_flash *g_flash; /* set by fake_flash_init */
static uint32_t g_payload_calls;
static uint64_t g_seed;   /* seed the sample state functions use */

static uint32_t read_u32_le(const uint8_t *p);

static const char *ghost_status_name(int rc)
{
    switch (rc) {
    case GHOST_OK:
        return "GHOST_OK";
    case GHOST_ERR_STORAGE:
        return "GHOST_ERR_STORAGE";
    case GHOST_ERR_CORRUPT:
        return "GHOST_ERR_CORRUPT";
    case GHOST_ERR_EXHAUSTED:
        return "GHOST_ERR_EXHAUSTED";
    case GHOST_ERR_ARGUMENT:
        return "GHOST_ERR_ARGUMENT";
    default:
        return "unknown code";
    }
}

static void trace_reset(void)
{
    g_trace[0] = '\0';
    g_note[0] = '\0';
    g_trace_shown = false;
    g_flash = NULL;
    g_payload_calls = 0u;
}

static void trace_set(const char *fmt, ...)
{
    if (g_trace[0] != '\0') {
        return;
    }
    va_list args;
    va_start(args, fmt);
    vsnprintf(g_trace, sizeof(g_trace), fmt, args);
    va_end(args);
}

static void note_set(const char *fmt, ...)
{
    va_list args;
    va_start(args, fmt);
    vsnprintf(g_note, sizeof(g_note), fmt, args);
    va_end(args);
}

static uint32_t test_crc32(const uint8_t *data, size_t length)
{
    uint32_t crc = UINT32_C(0xffffffff);
    for (size_t index = 0; index < length; ++index) {
        crc ^= data[index];
        for (unsigned int bit = 0; bit < 8u; ++bit) {
            const uint32_t mask = (uint32_t)-(int32_t)(crc & 1u);
            crc = (crc >> 1) ^ (UINT32_C(0xedb88320) & mask);
        }
    }
    return ~crc;
}

static uint32_t read_u32_le(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static bool slot_used(const uint8_t *slot)
{
    for (size_t index = 0; index < JOURNAL_RECORD_SIZE; ++index) {
        if (slot[index] != 0xffu) {
            return true;
        }
    }
    return false;
}

static void print_slot(uint32_t page, uint32_t slot)
{
    const uint32_t offset = page * GHOST_JOURNAL_PAGE_SIZE +
                            slot * JOURNAL_RECORD_SIZE;
    const uint8_t *raw = g_flash->bytes + offset;
    const bool magic_ok = read_u32_le(raw) == JOURNAL_MAGIC;
    const bool crc_ok = read_u32_le(raw + 32) == test_crc32(raw, 32u);
    const uint32_t commit = read_u32_le(raw + 36);

    printf("       page %u slot %u (offset %u): magic=%s gen=%u resume=%u "
           "erases=%u crc=%s commit=",
           page, slot, offset, magic_ok ? "ok" : "bad", read_u32_le(raw + 4),
           read_u32_le(raw + 8), read_u32_le(raw + 12), crc_ok ? "ok" : "bad");
    if (commit == JOURNAL_COMMIT) {
        printf("ok\n");
    } else if (commit == UINT32_MAX) {
        printf("missing\n");
    } else {
        printf("0x%08x\n", commit);
    }
}

static void dump_used_page(uint32_t page, const uint32_t *used,
                           uint32_t used_count)
{
    if (used_count > DUMP_HEAD_SLOTS + DUMP_TAIL_SLOTS) {
        for (uint32_t index = 0; index < DUMP_HEAD_SLOTS; ++index) {
            print_slot(page, used[index]);
        }
        printf("       ... %u more used slots ...\n",
               used_count - DUMP_HEAD_SLOTS - DUMP_TAIL_SLOTS);
        for (uint32_t index = used_count - DUMP_TAIL_SLOTS; index < used_count;
             ++index) {
            print_slot(page, used[index]);
        }
        return;
    }
    for (uint32_t index = 0; index < used_count; ++index) {
        print_slot(page, used[index]);
    }
}

/* The journal dump only explains a failure; every used slot shows its own
 * decode result, so a bad magic or CRC is visible instead of hidden. */
static void dump_journal(const struct fake_flash *flash)
{
    uint32_t used[JOURNAL_RECORDS_PER_PAGE];
    uint32_t total = 0u;

    for (uint32_t page = 0; page < GHOST_JOURNAL_PAGE_COUNT; ++page) {
        uint32_t used_count = 0u;
        for (uint32_t slot = 0; slot < JOURNAL_RECORDS_PER_PAGE; ++slot) {
            if (slot_used(flash->bytes + page * GHOST_JOURNAL_PAGE_SIZE +
                          slot * JOURNAL_RECORD_SIZE)) {
                used[used_count++] = slot;
            }
        }
        total += used_count;
        dump_used_page(page, used, used_count);
    }
    if (total == 0u) {
        printf("       (all 0xff: nothing was written)\n");
    }
}

static void print_fixture_details(void)
{
    /* Once per test; the journal dump alone already shows a missing commit or a
     * bad CRC, so it is printed even when no fixture call failed. */
    if (g_trace_shown ||
        (g_trace[0] == '\0' && g_note[0] == '\0' && g_flash == NULL)) {
        return;
    }
    g_trace_shown = true;
    if (g_trace[0] != '\0') {
        printf("       first fixture error in this test: %s\n", g_trace);
    }
    if (g_note[0] != '\0') {
        printf("       fixture note: %s\n", g_note);
    }
    if (g_flash != NULL) {
        printf("       journal on the fake flash:\n");
        dump_journal(g_flash);
    }
}

/* Prints the PASS/FAIL line and counts it; the caller prints its own detail
 * line, then print_fixture_details(), so the value that failed comes first. */
static void record(bool condition, const char *label)
{
    printf("[%s] %s\n", condition ? "PASS" : "FAIL", label);
    if (area_count > 0) {
        if (condition) {
            areas_seen[area_count - 1].passed++;
        } else {
            areas_seen[area_count - 1].failed++;
        }
    }
    if (!condition) {
        failures++;
    }
}

static void check(bool condition, const char *label)
{
    record(condition, label);
    if (!condition) {
        print_fixture_details();
    }
}

/* Count a passing check that prints no line of its own (a batched group
 * prints one summary line when every member passes). */
static void record_silent_pass(void)
{
    if (area_count > 0) {
        areas_seen[area_count - 1].passed++;
    }
}

/* Value-carrying variant: failing known-answer checks also print the values so
 * a participant can see what their code produced. */
static void check_u64(uint64_t expected, uint64_t actual, const char *label)
{
    record(expected == actual, label);
    if (expected != actual) {
        printf("       expected %016" PRIx64 "  got %016" PRIx64 "\n",
               expected, actual);
        print_fixture_details();
    }
}

static void check_bytes(const uint8_t *expected, const uint8_t *actual,
                        size_t length, const char *label)
{
    const bool same = memcmp(expected, actual, length) == 0;
    record(same, label);
    if (!same) {
        printf("       expected ");
        for (size_t index = 0; index < length; ++index) {
            printf("%02x", expected[index]);
        }
        printf("  got ");
        for (size_t index = 0; index < length; ++index) {
            printf("%02x", actual[index]);
        }
        printf("\n");
        print_fixture_details();
    }
}

/* Like the value checks, but the check also fails when the calls before it
 * failed. */
static void check_u32_ok(int status, uint32_t expected, uint32_t actual,
                         const char *label)
{
    record(status == 0 && expected == actual, label);
    if (status != 0) {
        printf("       a call before this check failed (status %d)\n", status);
    } else if (expected != actual) {
        printf("       expected %" PRIu32 "  got %" PRIu32 "\n", expected,
               actual);
    }
    if (status != 0 || expected != actual) {
        print_fixture_details();
    }
}

/* One check line; on failure, one detail line naming the first condition that failed. */
static void check_reboot(const char *label, int status, bool need_recovered,
                         bool recovered, uint32_t epoch, uint32_t min_epoch,
                         uint32_t after_epoch /* UINT32_MAX: no "greater than" bound */)
{
    const bool ok = status == 0 && (!need_recovered || recovered) &&
                    epoch != UINT32_MAX && epoch >= min_epoch &&
                    (after_epoch == UINT32_MAX || epoch > after_epoch);
    record(ok, label);
    if (ok) {
        return;
    }
    if (status != 0) {
        printf("       the reboot returned %d (%s), expected 0\n", status,
               ghost_status_name(status));
    } else if (need_recovered && !recovered) {
        printf("       recovered=0, expected 1: the reboot found no committed record\n");
    } else if (epoch == UINT32_MAX) {
        printf("       ghost_state_next_payload failed after the reboot (see the trace above)\n");
    } else if (epoch < min_epoch) {
        printf("       next emitted epoch %u, expected >= %u\n", epoch, min_epoch);
    } else if (after_epoch != UINT32_MAX && epoch <= after_epoch) {
        printf("       next emitted epoch %u, expected > %u (the epoch emitted before the cut)\n",
               epoch, after_epoch);
    }
    print_fixture_details();
}

static void begin_area(const char *area)
{
    if (area_count < MAX_AREAS) {
        areas_seen[area_count].name = area;
        areas_seen[area_count].passed = 0;
        areas_seen[area_count].failed = 0;
        area_count++;
    }
    printf("--- %s ---\n", area);
}

static void print_area_summary(void)
{
    printf("Suite summary by area:\n");
    for (int index = 0; index < area_count; ++index) {
        printf("  %-34s %3d/%d\n", areas_seen[index].name,
               areas_seen[index].passed,
               areas_seen[index].passed + areas_seen[index].failed);
    }
}

/* A payload that should verify gets its header fields printed when it does
 * not, so a wrong company ID, version, epoch or sector is visible. */
static void check_verified(const uint8_t payload[GHOST_PAYLOAD_SIZE],
                           bool accepted, const char *label)
{
    record(accepted, label);
    if (!accepted) {
        printf("       payload: ");
        for (size_t index = 0; index < GHOST_PAYLOAD_SIZE; ++index) {
            printf("%02x", payload[index]);
        }
        printf("\n");
        printf("       bytes 0..1 company ID 0x%04x (expected 0xF00D, 16 bits), "
               "byte 2 version %u (expected 3), bytes 4..7 epoch %u, bytes "
               "8..11 sector %u\n",
               (unsigned int)(payload[0] | ((unsigned int)payload[1] << 8)),
               (unsigned int)payload[2], read_u32_le(payload + 4),
               read_u32_le(payload + 8));
        print_fixture_details();
    }
}

static void fake_flash_init(struct fake_flash *flash)
{
    memset(flash, 0, sizeof(*flash));
    memset(flash->bytes, 0xff, sizeof(flash->bytes));
    g_flash = flash;
}

/* magic, CRC and commit all decode: the slot holds a committed record. */
static bool record_valid(uint32_t offset)
{
    const uint8_t *raw = g_flash->bytes + offset;
    return read_u32_le(raw) == JOURNAL_MAGIC &&
           read_u32_le(raw + 32) == test_crc32(raw, 32u) &&
           read_u32_le(raw + 36) == JOURNAL_COMMIT;
}

static int fake_read(void *context, uint32_t offset, void *data, size_t length)
{
    struct fake_flash *flash = context;
    if ((size_t)offset + length > sizeof(flash->bytes)) {
        trace_set("storage.read(offset=%u, length=%zu) refused: past the end of "
                  "the %u-byte journal",
                  offset, length, (unsigned int)sizeof(flash->bytes));
        return -1;
    }
    memcpy(data, flash->bytes + offset, length);
    return 0;
}

static int fake_write(void *context, uint32_t offset, const void *data,
                      size_t length)
{
    struct fake_flash *flash = context;
    const uint8_t *source = data;
    if ((size_t)offset + length > sizeof(flash->bytes)) {
        trace_set("storage.write(offset=%u, length=%zu) refused: past the end "
                  "of the %u-byte journal",
                  offset, length, (unsigned int)sizeof(flash->bytes));
        return -1;
    }

    for (size_t index = 0; index < length; ++index) {
        const uint8_t old = flash->bytes[offset + index];
        if ((old & source[index]) != source[index]) {
            trace_set("storage.write(offset=%u, length=%zu) needs a 0 to 1 bit "
                      "change at offset %u (flash holds 0x%02x, you wrote 0x%02x); "
                      "flash only clears bits, so the stored bytes are now "
                      "corrupt; erase the page first",
                      offset, length, offset + (uint32_t)index,
                      (unsigned int)old, (unsigned int)source[index]);
            break;
        }
    }

    flash->writes++;
    const bool body = length == 36u;
    if (body) {
        flash->body_writes++;
        flash->last_body_offset = offset;
    } else if (length == 4u) {
        flash->commit_writes++;
    }
    size_t written = length;
    bool cut = flash->fail_write == flash->writes;
    if (!cut && body && flash->cut_after_write > 0u) {
        if (--flash->cut_after_write == 0u) {
            cut = true;
        }
    }
    if (cut) {
        written = length / 2u;
        flash->cut_prefix_bytes = (uint32_t)written;
        if (body) {
            /* A cut body leaves the rest of the slot used but invalid, not
             * erased, so the next writer must not take the same slot. */
            for (size_t index = written; index < JOURNAL_RECORD_SIZE; ++index) {
                flash->bytes[offset + index] = (uint8_t)index;
            }
        }
        note_set("this test cut power at its write #%u (each test counts "
                 "its storage.write calls from 1 on a fresh flash; offset=%u, "
                 "length=%zu): the cut stored the first %zu of %zu bytes;%s "
                 "the call returned -1;%s the checks below are about its "
                 "reboot",
                 flash->writes, offset, length, written, length,
                 body ? " the rest of the slot is still erased;"
                      : " the commit word stays erased;",
                 body ? " the slot is not erased, so it cannot be taken again;"
                      : "");
    }
    for (size_t index = 0; index < written; ++index) {
        flash->bytes[offset + index] &= source[index];
    }
    return written == length ? 0 : -1;
}

static int fake_erase(void *context, uint32_t offset, size_t length)
{
    struct fake_flash *flash = context;
    if ((size_t)offset + length > sizeof(flash->bytes) ||
        offset % GHOST_JOURNAL_PAGE_SIZE != 0u ||
        length != GHOST_JOURNAL_PAGE_SIZE) {
        trace_set("storage.erase(offset=%u, length=%zu) refused: erase takes one "
                  "whole %u-byte page at offset 0 or %u",
                  offset, length, (unsigned int)GHOST_JOURNAL_PAGE_SIZE,
                  (unsigned int)GHOST_JOURNAL_PAGE_SIZE);
        return -1;
    }
    memset(flash->bytes + offset, 0xff, length);
    if (flash->erases < sizeof(flash->erase_offsets) / sizeof(flash->erase_offsets[0])) {
        flash->erase_offsets[flash->erases] = offset;
    }
    flash->erases++;
    return 0;
}

static struct ghost_storage storage_for(struct fake_flash *flash)
{
    const struct ghost_storage storage = {
        .context = flash,
        .read = fake_read,
        .write = fake_write,
        .erase = fake_erase,
    };
    return storage;
}

static uint32_t next_epoch(struct ghost_state *state, uint64_t seed)
{
    uint8_t payload[GHOST_PAYLOAD_SIZE];
    const uint32_t call = ++g_payload_calls;
    const uint32_t epoch = state->epoch;
    const uint32_t lease_end = state->lease_end;
    const uint32_t generation = state->generation;
    const uint32_t erase_count = state->erase_count;
    const int rc = ghost_state_next_payload(state, 0u, payload);
    if (rc != 0) {
        trace_set("ghost_state_next_payload call #%u returned %d (%s); state "
                  "before the call: epoch=%u lease_end=%u generation=%u "
                  "erase_count=%u",
                  call, rc, ghost_status_name(rc), epoch, lease_end, generation,
                  erase_count);
        return UINT32_MAX;
    }
    if (!ghost_verify_payload(seed, payload)) {
        trace_set("ghost_state_next_payload call #%u produced a payload for "
                  "epoch %u that ghost_verify_payload rejects",
                  call, ghost_payload_epoch(payload));
        return UINT32_MAX;
    }
    return ghost_payload_epoch(payload);
}

static int boot(struct ghost_state *state, uint64_t seed, uint32_t sector,
                const struct ghost_storage *storage, const char *why)
{
    const int rc = ghost_state_boot(state, seed, sector, storage);
    if (rc != 0 && g_trace[0] == '\0') {
        trace_set("ghost_state_boot (%s) returned %d (%s)", why, rc,
                  ghost_status_name(rc));
    }
    return rc;
}

/* The cut boot aborts on purpose: its -1 is the injected cut, not a fault. */
static void boot_without_trace(struct ghost_state *state,
                               const struct ghost_storage *storage)
{
    (void)ghost_state_boot(state, g_seed, 7u, storage);
}

static void test_sample_torn_body(void)
{
    trace_reset();
    g_seed = UINT64_C(0x0123456789abcdef);
    struct fake_flash flash;
    fake_flash_init(&flash);
    struct ghost_storage storage = storage_for(&flash);
    struct ghost_state state;
    int status = boot(&state, g_seed, 7u, &storage, "fresh journal");
    uint32_t emitted = UINT32_MAX;
    /* Emit through the fresh lease: epochs 0..15 (record 1, slot 0). */
    for (uint32_t index = 0; status == 0 && index < 16u; ++index) {
        emitted = next_epoch(&state, g_seed);
        status = emitted == UINT32_MAX ? -1 : 0;
    }
    /* The newest valid record is record 1 with resume epoch 16. The next boot
     * writes record 2 on slot 1; the cut takes power in the middle of its
     * body, so the torn slot holds no readable record. */
    const uint32_t newest_valid = read_u32_le(flash.bytes + 8u);
    flash.cut_after_write = 1u;
    struct ghost_state interrupted;
    boot_without_trace(&interrupted, &storage);
    flash.cut_after_write = 0u;
    const uint32_t torn_offset = flash.last_body_offset;
    const bool torn = flash.cut_prefix_bytes > 0u &&
                      flash.cut_prefix_bytes < JOURNAL_RECORD_SIZE &&
                      torn_offset == JOURNAL_RECORD_SIZE;
    check(torn, "the cut lands in the body of record 2 (offset 40)");

    struct ghost_state recovered;
    status = boot(&recovered, g_seed, 7u, &storage, "reboot after the cut");
    const uint32_t next = status == 0 ? next_epoch(&recovered, g_seed) : 0u;
    /* The reboot skips two lease widths past the newest valid resume epoch. */
    const uint32_t expected_min = newest_valid + 2u * GHOST_RATCHET_LEASE_EPOCHS;
    check(status == 0, "reboot after a torn body returns 0");
    if (status != 0) {
        printf("       the reboot returned %d (%s), expected 0\n", status,
               ghost_status_name(status));
        print_fixture_details();
    }
    check(status == 0 && recovered.recovered,
          "reboot after a torn body comes back recovered");
    check_reboot("reboot after a torn body emits at least two leases past the "
                 "newest valid resume epoch", status, true, recovered.recovered,
                 next, expected_min, emitted);
    check(status == 0 && flash.last_body_offset > torn_offset,
          "the next record starts past the torn slot (it is not written again)");
    if (status == 0 && flash.last_body_offset <= torn_offset) {
        printf("       next record at offset %u, expected past the torn slot at "
               "%u\n", flash.last_body_offset, torn_offset);
        print_fixture_details();
    }
}

static void test_sample_page_rollover(void)
{
    trace_reset();
    g_seed = UINT64_C(0x0123456789abcdef);
    struct fake_flash flash;
    fake_flash_init(&flash);
    const struct ghost_storage storage = storage_for(&flash);
    struct ghost_state state;
    int status = boot(&state, g_seed, 7u, &storage, "fresh journal");
    /* Fill page 0 with its 102 slots: the fresh record is slot 0, then one
     * record per lease (16 emits): 102 records of 16 emits. */
    const uint32_t fill_emits =
        JOURNAL_RECORDS_PER_PAGE * GHOST_RATCHET_LEASE_EPOCHS;
    for (uint32_t index = 0; status == 0 && index < fill_emits; ++index) {
        status = next_epoch(&state, g_seed) == UINT32_MAX ? -1 : 0;
    }
    const uint32_t last_slot_offset =
        (JOURNAL_RECORDS_PER_PAGE - 1u) * JOURNAL_RECORD_SIZE;
    check_u32_ok(status, 0u, flash.erases,
                 "no erase while page 0 fills");
    check(status == 0 && record_valid(last_slot_offset),
          "page 0's last slot (offset 4040) holds a valid record before rollover");

    status = next_epoch(&state, g_seed) == UINT32_MAX ? -1 : 0;
    check_u32_ok(status, GHOST_JOURNAL_PAGE_SIZE, flash.last_body_offset,
                 "the next record goes to slot 0 of page 1 (offset 4096)");
    check_u32_ok(status, 1u, flash.erases,
                 "page 1 was erased exactly once before that write");
    check(status == 0 && flash.erase_offsets[0] == GHOST_JOURNAL_PAGE_SIZE,
          "the erased page is page 1 (offset 4096)");
    check(status == 0 && record_valid(last_slot_offset),
          "page 0's last record is still valid (magic, CRC, commit)");
}

/* Reboot a copy of `base` after `corrupt` edits the newest record and return
 * the next epoch the reboot emits. */
typedef void (*corrupt_fn)(struct fake_flash *flash);

static bool corrupted_record_next_epoch(const struct fake_flash *base,
                                        corrupt_fn corrupt, const char *why,
                                        uint32_t *next_out)
{
    trace_reset();
    g_seed = UINT64_C(0x0badc0de12345678);
    struct fake_flash flash = *base;
    if (corrupt != NULL) {
        corrupt(&flash);
    }
    const struct ghost_storage storage = storage_for(&flash);
    struct ghost_state state;
    const int status = boot(&state, g_seed, 7u, &storage, why);
    if (status != 0) {
        return false;
    }
    *next_out = next_epoch(&state, g_seed);
    return *next_out != UINT32_MAX;
}

static void corrupt_bad_crc(struct fake_flash *flash)
{
    flash->bytes[JOURNAL_RECORD_SIZE + 32u] ^= 0x80u;
}

static void corrupt_wrong_magic(struct fake_flash *flash)
{
    flash->bytes[JOURNAL_RECORD_SIZE] ^= 0xa5u;
}

static void corrupt_body_length(struct fake_flash *flash)
{
    /* One body byte changed after the CRC was written: the body no longer
     * matches the CRC computed over the 36-byte record header. */
    flash->bytes[JOURNAL_RECORD_SIZE + 12u] ^= 0x01u;
}

static void corrupt_erased_commit(struct fake_flash *flash)
{
    memset(flash->bytes + JOURNAL_RECORD_SIZE + 36u, 0xff, 4u);
}

static void test_sample_corrupted_record(void)
{
    trace_reset();
    g_seed = UINT64_C(0x0badc0de12345678);
    struct fake_flash flash;
    fake_flash_init(&flash);
    struct ghost_storage storage = storage_for(&flash);
    struct ghost_state state;
    int status = boot(&state, g_seed, 7u, &storage, "fresh journal");
    /* Emit through the fresh lease: epochs 0..15. The next record is written
     * just after, at epoch 16, on slot 1. */
    for (uint32_t index = 0; status == 0 && index < 17u; ++index) {
        status = next_epoch(&state, g_seed) == UINT32_MAX ? -1 : 0;
    }
    /* Slot 0 holds the fresh record (resume epoch 16); slot 1 holds the
     * record written for epoch 16 (resume epoch 32). The reboot after that
     * skips the epoch range that may have been used since slot 0. */
    const uint32_t slot0_epoch = read_u32_le(flash.bytes + 8u);
    check(status == 0 && slot0_epoch == GHOST_RATCHET_LEASE_EPOCHS &&
              record_valid(0u) && record_valid(JOURNAL_RECORD_SIZE),
          "the fixture has two valid records (slot 0 and slot 1)");

    static const struct {
        const char *label;
        corrupt_fn corrupt;
    } cases[] = {
        {"a bad CRC in the newest record is rejected", corrupt_bad_crc},
        {"a wrong magic in the newest record is rejected", corrupt_wrong_magic},
        {"a body byte changed after the CRC is rejected", corrupt_body_length},
        {"an erased commit word in the newest record is rejected", corrupt_erased_commit},
    };
    uint32_t clean = UINT32_MAX;
    const bool clean_ok =
        corrupted_record_next_epoch(&flash, NULL, "clean reboot", &clean);
    for (size_t index = 0; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint32_t next = UINT32_MAX;
        const bool ok = corrupted_record_next_epoch(&flash, cases[index].corrupt,
                                                    cases[index].label, &next);
        /* The corrupted slot is the newest one, so the reboot must move past
         * what that slot's lease reserved even with the newest record gone. */
        check(clean_ok && ok && next >= clean,
              cases[index].label);
        if (!clean_ok || !ok || next < clean) {
            printf("       next epoch after the reboot: %u, clean reboot: %u\n",
                   next, clean);
        }
    }
}

/* Journal checkpoint 1: a slot whose body disagrees with its CRC-32 must be
 * rejected; with no valid record the boot conservatively skips two leases. */
static void test_sample_crc32_rejects_corrupt_record(void)
{
    trace_reset();
    g_seed = UINT64_C(0x0123456789abcdef);
    struct fake_flash flash;
    fake_flash_init(&flash);
    memcpy(flash.bytes, worked_record, sizeof(worked_record));
    /* The worked record stores CRC 0x282EDA3D; change a body byte without
     * updating the CRC so the record must fail the CRC check. */
    flash.bytes[16] ^= 0x01u;
    const struct ghost_storage storage = storage_for(&flash);
    struct ghost_state state;
    const int status = boot(&state, g_seed, 7u, &storage,
                            "record whose body does not match its CRC-32");
    check(status == 0 && state.recovered &&
              state.epoch == 2u * GHOST_RATCHET_LEASE_EPOCHS,
          "journal checkpoint 1: a record whose body does not match its "
          "CRC-32 is rejected");
    check(status == 0 && state.lease_end == 3u * GHOST_RATCHET_LEASE_EPOCHS &&
              state.generation == 1u && state.erase_count == 0u,
          "journal checkpoint 1: the boot then reserves a fresh lease at "
          "epoch 32");
    check(status == 0 && flash.last_body_offset == JOURNAL_RECORD_SIZE,
          "journal checkpoint 1: the corrupt slot is skipped, not rewritten");
}

/* Journal checkpoint 2: decode one known committed record (magic, commit,
 * CRC-32, generation, resume epoch and key). */
static void test_sample_decode_worked_record(void)
{
    trace_reset();
    g_seed = UINT64_C(0x0123456789abcdef);
    struct fake_flash flash;
    fake_flash_init(&flash);
    memcpy(flash.bytes, worked_record, sizeof(worked_record));
    const struct ghost_storage storage = storage_for(&flash);
    struct ghost_state state;
    const int status = boot(&state, g_seed, 7u, &storage,
                            "known committed record");
    check(status == 0 && state.recovered,
          "journal checkpoint 2: the worked record boots as recovered state");
    check(status == 0 && state.epoch == GHOST_RATCHET_LEASE_EPOCHS &&
              state.lease_end == 2u * GHOST_RATCHET_LEASE_EPOCHS,
          "journal checkpoint 2: its resume epoch 16 becomes the RAM epoch "
          "and the boot reserves 32");
    check(status == 0 && state.generation == 2u && state.erase_count == 0u,
          "journal checkpoint 2: generation 1 is decoded and the boot writes "
          "generation 2");
    check(status == 0 && memcmp(state.epoch_key, epoch16_key,
                                sizeof(epoch16_key)) == 0,
          "journal checkpoint 2: the decoded key is the epoch-16 known answer");
    check(status == 0 && next_epoch(&state, g_seed) == 16u,
          "journal checkpoint 2: the next emitted payload is for epoch 16");
}

/* Journal checkpoint 3: all non-erased slots are corrupt, so there is no
 * valid record at all; the boot must not trust any of them. */
static void test_sample_all_records_corrupt(void)
{
    trace_reset();
    g_seed = UINT64_C(0x0123456789abcdef);
    struct fake_flash flash;
    fake_flash_init(&flash);
    memcpy(flash.bytes, worked_record, sizeof(worked_record));
    flash.bytes[16] ^= 0x01u;
    memcpy(flash.bytes + JOURNAL_RECORD_SIZE, worked_record,
           sizeof(worked_record));
    flash.bytes[JOURNAL_RECORD_SIZE] ^= 0xa5u;
    memcpy(flash.bytes + GHOST_JOURNAL_PAGE_SIZE, worked_record,
           sizeof(worked_record));
    memset(flash.bytes + GHOST_JOURNAL_PAGE_SIZE + 36u, 0xff, 4u);
    const struct ghost_storage storage = storage_for(&flash);
    struct ghost_state state;
    const int status = boot(&state, g_seed, 7u, &storage,
                            "every non-erased slot corrupt");
    check(status == 0 && state.recovered &&
              state.epoch == 2u * GHOST_RATCHET_LEASE_EPOCHS,
          "journal checkpoint 3: with every record corrupt no valid record is "
          "decoded and the boot skips two leases");
    check(status == 0 && state.lease_end == 3u * GHOST_RATCHET_LEASE_EPOCHS &&
              state.generation == 1u && state.erase_count == 0u,
          "journal checkpoint 3: the boot starts at RAM epoch 32 and writes "
          "generation 1 with resume epoch 48");
    check(status == 0 &&
              flash.last_body_offset == 2u * JOURNAL_RECORD_SIZE,
          "journal checkpoint 3: the new record goes into the first erased "
          "slot after the corrupt records");
}

int main(void)
{
    uint8_t key[16];
    uint8_t message[64];

    begin_area("SipHash and wire contract");
    trace_reset();
    for (size_t index = 0; index < sizeof(key); ++index) {
        key[index] = (uint8_t)index;
    }
    for (size_t index = 0; index < sizeof(message); ++index) {
        message[index] = (uint8_t)index;
    }
    bool all_siphash_match = true;
    for (size_t length = 0; length < 64u; ++length) {
        const uint64_t actual = ghost_siphash24(key, message, length);
        if (actual == siphash24_vectors[length]) {
            record_silent_pass();
            continue;
        }
        all_siphash_match = false;
        char label[64];
        snprintf(label, sizeof(label), "SipHash-2-4 vector length=%zu", length);
        check_u64(siphash24_vectors[length], actual, label);
    }
    if (all_siphash_match) {
        printf("[PASS] SipHash-2-4 all 64 vectors match\n");
    }

    const uint64_t seed = UINT64_C(0x0123456789abcdef);
    ghost_ratchet_key(seed, 16u, key);
    check_bytes(epoch16_key, key, 16, "ratchet reaches the epoch-16 known answer");

    uint8_t worked_packet[GHOST_PAYLOAD_SIZE];
    uint8_t first[GHOST_PAYLOAD_SIZE];
    uint8_t rotated[GHOST_PAYLOAD_SIZE];
    uint8_t other_seed[GHOST_PAYLOAD_SIZE];
    ghost_build_payload(seed, 7u, 41u, GHOST_FLAG_DISTRESS, worked_packet);
    ghost_build_payload(seed, 7u, 0u, GHOST_FLAG_DISTRESS, first);
    ghost_build_payload(seed, 7u, 1u, GHOST_FLAG_DISTRESS, rotated);
    ghost_build_payload(seed ^ 1u, 7u, 41u, GHOST_FLAG_DISTRESS, other_seed);
    check_bytes(payload_vector, worked_packet, sizeof(worked_packet),
                "complete 28-byte v3 payload contract vector");
    check(ghost_payload_eid(worked_packet) !=
              ghost_payload_eid(other_seed),
          "ephemeral id is bound to the device seed for one epoch and sector");
    check_verified(first, ghost_verify_payload(seed, first),
                   "valid v3 payload is accepted");
    check(ghost_payload_eid(first) != ghost_payload_eid(rotated),
          "ratcheted EID changes every epoch");
    first[3] ^= GHOST_FLAG_DISTRESS;
    check(!ghost_verify_payload(seed, first), "tampered flags are rejected");

    const char *const level = getenv("GHOSTTAG_LEVEL");
    if (level != NULL && strcmp(level, "1") == 0) {
        /* Level 1 has no journal. */
        print_area_summary();
        printf("PROTOCOL_TESTS failures=%d\n", failures);
        return failures == 0 ? 0 : 1;
    }

    begin_area("journal record checkpoints");
    test_sample_crc32_rejects_corrupt_record();
    test_sample_decode_worked_record();
    test_sample_all_records_corrupt();

    begin_area("normal recovery and write budget");
    trace_reset();
    struct fake_flash flash;
    fake_flash_init(&flash);
    struct ghost_storage storage = storage_for(&flash);
    struct ghost_state state;
    int status = boot(&state, seed, 7u, &storage, "fresh journal");
    check(status == 0, "fresh state reserves a durable epoch lease");
    check(status == 0 && read_u32_le(flash.bytes + 8) == 16u,
          "fresh record stores resume epoch 16 at bytes 8..11");
    check_bytes(worked_record, flash.bytes, 40u,
                "fresh record matches the worked 40-byte example");
    uint32_t before_cut = 0u;
    if (status == 0) {
        for (uint32_t index = 0; index < 4u; ++index) {
            const uint32_t epoch = next_epoch(&state, seed);
            status = epoch == UINT32_MAX ? -1 : 0;
            if (status == 0) {
                before_cut = epoch;
            }
        }
    }
    check(status == 0 && before_cut == 3u,
          "RAM advances inside one reserved lease");

    struct ghost_state recovered;
    status = boot(&recovered, seed, 7u, &storage, "reboot of a clean journal");
    check(status == 0 && recovered.recovered,
          "reboot recovers a committed journal record");
    const uint32_t after_cut = status == 0 ? next_epoch(&recovered, seed) : 0u;
    check_reboot("power cut skips every possibly used epoch", status, false,
                 recovered.recovered, after_cut, GHOST_RATCHET_LEASE_EPOCHS,
                 UINT32_MAX);
    check(status == 0 && ghost_verify_payload(seed, rotated),
          "gateway can verify the recovered ratchet epoch");
    check(status == 0 &&
              ghost_state_energy_units(&recovered, 2u) <=
                  GHOST_RUNTIME_ENERGY_BUDGET,
          "runtime flash and advertising energy stays in budget");

    begin_area("torn body recovery");
    test_sample_torn_body();

    begin_area("corrupted record");
    test_sample_corrupted_record();

    begin_area("page rollover");
    test_sample_page_rollover();

    begin_area("endurance (2000 epochs)");
    trace_reset();
    struct fake_flash endurance;
    fake_flash_init(&endurance);
    storage = storage_for(&endurance);
    status = boot(&state, seed, 7u, &storage, "fresh journal");
    uint32_t last = UINT32_MAX;
    for (uint32_t index = 0; status == 0 && index < 2000u; ++index) {
        last = next_epoch(&state, seed);
        status = last == UINT32_MAX ? -1 : 0;
    }

    check(status == 0 && last == 1999u,
          "2000 sequential payloads preserve exact ratchet ordering");
    check(status == 0 && endurance.writes <= 252u,
          "2000 epochs need at most 252 flash writes");
    check_u32_ok(status, 1u, endurance.erases,
                 "two-page journal needs one erase across 2000 epochs");
    check(status == 0 && endurance.body_writes == endurance.commit_writes,
          "every durable record has exactly one final commit");

    print_area_summary();
    printf("PROTOCOL_TESTS failures=%d\n", failures);
    return failures == 0 ? 0 : 1;
}