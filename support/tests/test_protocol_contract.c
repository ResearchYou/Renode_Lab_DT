#include <inttypes.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "ghost_protocol.h"

_Static_assert(GHOST_COMPANY_ID == 0xF00Du,
               "company id is part of the wire contract");
_Static_assert(GHOST_PROTOCOL_VERSION == 3u, "protocol version is fixed");
_Static_assert(GHOST_PAYLOAD_SIZE == 28u, "BLE payload budget is fixed");
_Static_assert(GHOST_FLAG_DISTRESS == 0x01u, "distress flag is fixed");
_Static_assert(GHOST_RATCHET_LEASE_EPOCHS == 16u,
               "persistent leases contain 16 epochs");
_Static_assert(GHOST_JOURNAL_PAGE_COUNT == 2u,
               "the journal alternates between two pages");

static int failures;

/* Pass/fail counts per area, printed as "Suite summary by area:" at the end. */
#define MAX_AREAS 8
static struct {
    const char *name;
    int passed;
    int failed;
} areas_seen[MAX_AREAS];
static int area_count;

static uint32_t read_u32_le(const uint8_t *p);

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

struct fake_flash {
    uint8_t bytes[GHOST_JOURNAL_SIZE];
    uint32_t writes;
    uint32_t erases;
    uint32_t body_writes;
    uint32_t commit_writes;
    uint32_t fail_write;
    uint32_t last_body_offset;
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

    printf("       page %u slot %u (offset %u): magic=%s gen=%" PRIu32
           " resume=%" PRIu32 " erases=%" PRIu32 " crc=%s commit=",
           page, slot, offset, magic_ok ? "ok" : "bad", read_u32_le(raw + 4),
           read_u32_le(raw + 8), read_u32_le(raw + 12), crc_ok ? "ok" : "bad");
    if (commit == JOURNAL_COMMIT) {
        printf("ok\n");
    } else if (commit == UINT32_MAX) {
        printf("missing\n");
    } else {
        printf("0x%08" PRIX32 "\n", commit);
    }
}

static void dump_used_page(uint32_t page, const uint32_t *used,
                           uint32_t used_count)
{
    if (used_count > DUMP_HEAD_SLOTS + DUMP_TAIL_SLOTS) {
        for (uint32_t index = 0; index < DUMP_HEAD_SLOTS; ++index) {
            print_slot(page, used[index]);
        }
        printf("       ... %" PRIu32 " more used slots ...\n",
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

static void check_u32(uint32_t expected, uint32_t actual, const char *label)
{
    record(expected == actual, label);
    if (expected != actual) {
        printf("       expected %" PRIu32 "  got %" PRIu32 "\n", expected,
               actual);
        print_fixture_details();
    }
}

/* Like check_u32, but the check also fails when the calls before it failed. */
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
        printf("       next emitted epoch %" PRIu32 ", expected >= %" PRIu32 "\n",
               epoch, min_epoch);
    } else if (after_epoch != UINT32_MAX && epoch <= after_epoch) {
        printf("       next emitted epoch %" PRIu32 ", expected > %" PRIu32
               " (the epoch emitted before the cut)\n", epoch, after_epoch);
    }
    print_fixture_details();
}

/* A payload that should verify gets its header fields printed when it does
 * not, so a wrong company ID, version, epoch or sector is visible. */
static void check_verified(const uint8_t payload[GHOST_PAYLOAD_SIZE],
                           uint64_t seed, bool accepted, const char *label)
{
    record(accepted, label);
    if (!accepted) {
        printf("       payload: ");
        for (size_t index = 0; index < GHOST_PAYLOAD_SIZE; ++index) {
            printf("%02x", payload[index]);
        }
        printf("\n");
        printf("       bytes 0..1 company ID 0x%04x (expected 0xF00D, 16 bits), "
               "byte 2 version %u (expected 3), bytes 4..7 epoch %" PRIu32
               ", bytes 8..11 sector %" PRIu32 "\n",
               (unsigned int)(payload[0] | ((unsigned int)payload[1] << 8)),
               (unsigned int)payload[2], read_u32_le(payload + 4),
               read_u32_le(payload + 8));
        (void)seed;
        print_fixture_details();
    }
}

static uint32_t read_u32_le(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void write_u32_le(uint8_t *p, uint32_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
    p[2] = (uint8_t)(value >> 16);
    p[3] = (uint8_t)(value >> 24);
}

static void write_u64_le(uint8_t *p, uint64_t value)
{
    write_u32_le(p, (uint32_t)value);
    write_u32_le(p + 4, (uint32_t)(value >> 32));
}

static void mac_key(const uint8_t epoch_key[16], uint8_t out[16])
{
    memcpy(out, epoch_key, 16u);
    out[0] ^= 0x4du;
    out[7] ^= 0x41u;
    out[8] ^= 0x43u;
    out[15] ^= 0xa7u;
}

static void resign_payload(uint64_t seed,
                           uint8_t payload[GHOST_PAYLOAD_SIZE])
{
    uint8_t key[16];
    uint8_t auth_key[16];
    ghost_ratchet_key(seed, read_u32_le(payload + 4), key);
    mac_key(key, auth_key);
    write_u64_le(payload + 20, ghost_siphash24(auth_key, payload, 20u));
}

static bool contains_bytes(const uint8_t *haystack, size_t haystack_length,
                           const uint8_t *needle, size_t needle_length)
{
    if (needle_length > haystack_length) {
        return false;
    }
    for (size_t index = 0; index + needle_length <= haystack_length;
         ++index) {
        if (memcmp(haystack + index, needle, needle_length) == 0) {
            return true;
        }
    }
    return false;
}

static void fake_flash_init(struct fake_flash *flash)
{
    memset(flash, 0, sizeof(*flash));
    memset(flash->bytes, 0xff, sizeof(flash->bytes));
    flash->last_body_offset = UINT32_MAX;
    g_flash = flash;
}

static int fake_read(void *context, uint32_t offset, void *data, size_t length)
{
    struct fake_flash *flash = context;
    if ((size_t)offset + length > sizeof(flash->bytes)) {
        trace_set("storage.read(offset=%" PRIu32 ", length=%zu) refused: past "
                  "the end of the %u-byte journal",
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
        trace_set("storage.write(offset=%" PRIu32 ", length=%zu) refused: past "
                  "the end of the %u-byte journal",
                  offset, length, (unsigned int)sizeof(flash->bytes));
        return -1;
    }

    flash->writes++;
    if (length == 36u) {
        flash->body_writes++;
        flash->last_body_offset = offset;
    } else if (length == 4u) {
        flash->commit_writes++;
    }

    for (size_t index = 0; index < length; ++index) {
        const uint8_t old = flash->bytes[offset + index];
        if ((old & source[index]) != source[index]) {
            trace_set("storage.write(offset=%" PRIu32 ", length=%zu) needs a 0 to "
                      "1 bit change at offset %" PRIu32 " (flash holds 0x%02x, "
                      "you wrote 0x%02x); flash only clears bits, so the stored "
                      "bytes are now corrupt; erase the page first",
                      offset, length, offset + (uint32_t)index,
                      (unsigned int)old, (unsigned int)source[index]);
            break;
        }
    }

    size_t written = length;
    if (flash->fail_write == flash->writes) {
        written = length / 2u;
        note_set("this test cut power on purpose at its write #%" PRIu32
                 " (each test counts its storage.write calls from 1 on a fresh "
                 "flash; offset=%" PRIu32 ", length=%zu): the cut stored the "
                 "first %zu of %zu bytes;%s the call returned -1; the boot "
                 "under test stops here and the checks below are about its "
                 "reboot",
                 flash->writes, offset, length, written, length,
                 length == JOURNAL_RECORD_SIZE
                     ? " the rest of the slot is still erased;"
                     : " the commit word stays erased;");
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
        trace_set("storage.erase(offset=%" PRIu32 ", length=%zu) refused: erase "
                  "takes one whole %u-byte page at offset 0 or %u",
                  offset, length, (unsigned int)GHOST_JOURNAL_PAGE_SIZE,
                  (unsigned int)GHOST_JOURNAL_PAGE_SIZE);
        return -1;
    }
    memset(flash->bytes + offset, 0xff, length);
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
        trace_set("ghost_state_next_payload call #%" PRIu32 " returned %d (%s); "
                  "state before the call: epoch=%" PRIu32 " lease_end=%" PRIu32
                  " generation=%" PRIu32 " erase_count=%" PRIu32,
                  call, rc, ghost_status_name(rc), epoch, lease_end, generation,
                  erase_count);
        return UINT32_MAX;
    }
    if (!ghost_verify_payload(seed, payload)) {
        trace_set("ghost_state_next_payload call #%" PRIu32 " produced a payload "
                  "for epoch %" PRIu32 " that ghost_verify_payload rejects",
                  call, ghost_payload_epoch(payload));
        return UINT32_MAX;
    }
    return ghost_payload_epoch(payload);
}

static int boot(struct ghost_state *state, uint64_t seed, uint32_t sector,
                const struct ghost_storage *storage, const char *why)
{
    const int rc = ghost_state_boot(state, seed, sector, storage);
    if (rc != 0) {
        trace_set("ghost_state_boot (%s) returned %d (%s)", why, rc,
                  ghost_status_name(rc));
    }
    return rc;
}

/* The boot the fixture cuts is expected to fail: its error is the injected cut
 * (the fixture note says which write), not a fault, so it is not recorded as the
 * first fixture error. If the boot never reached the armed write, say so. */
static int boot_during_cut(struct ghost_state *state, uint64_t seed,
                           const struct ghost_storage *storage,
                           const struct fake_flash *flash)
{
    const uint32_t armed = flash->fail_write;
    const uint32_t writes_before = flash->writes;
    const int rc = ghost_state_boot(state, seed, 7u, storage);
    if (flash->writes < armed) {
        note_set("this test armed a power cut at its write #%" PRIu32 " (counted "
                 "from 1 on a fresh flash; write %" PRIu32 " of the boot), but the "
                 "boot made only %" PRIu32 " writes, so the cut never happened",
                 armed, armed - writes_before, flash->writes - writes_before);
    }
    return rc;
}

static void test_siphash_and_wire_contract(void)
{
    trace_reset();
    uint8_t key[16];
    uint8_t message[64];
    for (size_t index = 0; index < sizeof(key); ++index) {
        key[index] = (uint8_t)index;
    }
    for (size_t index = 0; index < sizeof(message); ++index) {
        message[index] = (uint8_t)index;
    }

    for (size_t length = 0; length < 64u; ++length) {
        char label[64];
        snprintf(label, sizeof(label), "SipHash-2-4 vector length=%zu",
                 length);
        check_u64(siphash24_vectors[length],
                  ghost_siphash24(key, message, length), label);
    }

    const uint64_t seed = UINT64_C(0x0123456789abcdef);
    uint8_t ratcheted[16];
    uint8_t previous[16];
    ghost_ratchet_key(seed, 15u, previous);
    ghost_ratchet_key(seed, 16u, ratcheted);
    check_bytes(epoch16_key, ratcheted, sizeof(ratcheted),
                "ratchet reaches the epoch-16 known answer");
    check(memcmp(ratcheted, previous, sizeof(ratcheted)) != 0,
          "ratchet changes the complete key schedule by epoch");

    uint8_t first[GHOST_PAYLOAD_SIZE];
    uint8_t repeated[GHOST_PAYLOAD_SIZE];
    uint8_t rotated[GHOST_PAYLOAD_SIZE];
    uint8_t other_sector[GHOST_PAYLOAD_SIZE];
    uint8_t other_seed[GHOST_PAYLOAD_SIZE];
    ghost_build_payload(seed, 7u, 41u, GHOST_FLAG_DISTRESS, first);
    ghost_build_payload(seed, 7u, 41u, GHOST_FLAG_DISTRESS, repeated);
    ghost_build_payload(seed, 7u, 42u, GHOST_FLAG_DISTRESS, rotated);
    ghost_build_payload(seed, 8u, 41u, GHOST_FLAG_DISTRESS, other_sector);
    ghost_build_payload(seed ^ 1u, 7u, 41u, GHOST_FLAG_DISTRESS, other_seed);

    check_bytes(payload_vector, first, sizeof(first),
                "complete 28-byte v3 payload contract vector");
    check(memcmp(first, repeated, sizeof(first)) == 0,
          "payload generation is deterministic");
    check(first[0] == 0x0du && first[1] == 0xf0u,
          "company id is encoded little-endian");
    check(first[2] == GHOST_PROTOCOL_VERSION, "protocol version is encoded");
    check(first[3] == GHOST_FLAG_DISTRESS, "flags are encoded");
    check_u32(41u, ghost_payload_epoch(first),
              "epoch is encoded little-endian");
    check_u32(7u, ghost_payload_sector(first),
              "sector is encoded little-endian");
    check_verified(first, seed, ghost_verify_payload(seed, first),
                   "valid payload is accepted");
    check(ghost_payload_eid(first) != ghost_payload_eid(rotated),
          "ephemeral id rotates with the ratcheted epoch");
    check(ghost_payload_eid(first) != ghost_payload_eid(other_sector),
          "ephemeral id is bound to sector");
    check(ghost_payload_eid(first) != ghost_payload_eid(other_seed),
          "ephemeral id is bound to device seed");
    check(!ghost_verify_payload(seed ^ 1u, first),
          "wrong fleet seed is rejected");

    uint8_t preserved[GHOST_PAYLOAD_SIZE];
    memcpy(preserved, first, sizeof(preserved));
    (void)ghost_verify_payload(seed, first);
    check(memcmp(first, preserved, sizeof(first)) == 0,
          "verification does not modify the packet");

    for (size_t index = 0; index < GHOST_PAYLOAD_SIZE; ++index) {
        uint8_t tampered[GHOST_PAYLOAD_SIZE];
        char label[64];
        memcpy(tampered, first, sizeof(tampered));
        tampered[index] ^= 0x01u;
        snprintf(label, sizeof(label), "tamper at byte %zu is rejected", index);
        check(!ghost_verify_payload(seed, tampered), label);
    }

    uint8_t forged[GHOST_PAYLOAD_SIZE];
    memcpy(forged, first, sizeof(forged));
    forged[0] ^= 0x01u;
    resign_payload(seed, forged);
    check(!ghost_verify_payload(seed, forged),
          "re-signed wrong company id is rejected");

    memcpy(forged, first, sizeof(forged));
    forged[2] = 2u;
    resign_payload(seed, forged);
    check(!ghost_verify_payload(seed, forged),
          "re-signed wrong protocol version is rejected");

    memcpy(forged, first, sizeof(forged));
    forged[12] ^= 0x80u;
    resign_payload(seed, forged);
    check(!ghost_verify_payload(seed, forged),
          "re-signed wrong ephemeral id is rejected");

    memcpy(forged, first, sizeof(forged));
    write_u32_le(forged + 4, UINT32_C(1000001));
    check(!ghost_verify_payload(seed, forged),
          "unreasonable ratchet epoch is rejected before derivation");

    uint8_t seed_little_endian[8];
    uint8_t seed_big_endian[8];
    write_u64_le(seed_little_endian, seed);
    for (size_t index = 0; index < sizeof(seed_big_endian); ++index) {
        seed_big_endian[index] = seed_little_endian[7u - index];
    }
    check(!contains_bytes(first, sizeof(first), seed_little_endian,
                          sizeof(seed_little_endian)),
          "stable seed is absent in little-endian form");
    check(!contains_bytes(first, sizeof(first), seed_big_endian,
                          sizeof(seed_big_endian)),
          "stable seed is absent in big-endian form");
}

static void test_normal_recovery_and_budget(void)
{
    trace_reset();
    const uint64_t seed = UINT64_C(0x0123456789abcdef);
    struct fake_flash flash;
    fake_flash_init(&flash);
    struct ghost_storage storage = storage_for(&flash);
    struct ghost_state state;

    int status = boot(&state, seed, 7u, &storage, "fresh journal");
    check(status == 0 && !state.recovered,
          "fresh boot reserves state without claiming recovery");
    check(status == 0 && state.epoch == 0u && state.lease_end == 16u,
          "fresh state durably reserves epochs 0 through 15");
    record(flash.body_writes == 1u && flash.commit_writes == 1u,
           "journal body is followed by a distinct commit write");
    if (flash.body_writes != 1u || flash.commit_writes != 1u) {
        printf("       expected body_writes=1 commit_writes=1  got "
               "body_writes=%" PRIu32 " commit_writes=%" PRIu32 "\n",
               flash.body_writes, flash.commit_writes);
        print_fixture_details();
    }

    uint32_t before_cut = UINT32_MAX;
    for (uint32_t index = 0; status == 0 && index < 4u; ++index) {
        before_cut = next_epoch(&state, seed);
        status = before_cut == UINT32_MAX ? -1 : 0;
    }
    check_u32_ok(status, 3u, before_cut, "RAM advances inside the reserved lease");

    struct ghost_state recovered;
    status = boot(&recovered, seed, 7u, &storage, "reboot of a clean journal");
    check(status == 0 && recovered.recovered,
          "reboot recovers the newest committed record");
    const uint32_t after_cut = status == 0 ? next_epoch(&recovered, seed) : 0u;
    check_reboot("power cut skips every possibly emitted epoch", status, false,
                 recovered.recovered, after_cut, GHOST_RATCHET_LEASE_EPOCHS,
                 UINT32_MAX);
    check(after_cut > before_cut, "reboot never reuses an emitted epoch");
    check(status == 0 &&
              ghost_state_energy_units(&recovered, 8u) <=
                  GHOST_RUNTIME_ENERGY_BUDGET,
          "recovery and advertisements stay in the runtime energy budget");
}

static void test_torn_write_recovery(uint32_t failing_write_delta,
                                     const char *failure_label,
                                     const char *recovery_label)
{
    trace_reset();
    const uint64_t seed = UINT64_C(0x0123456789abcdef);
    struct fake_flash flash;
    fake_flash_init(&flash);
    struct ghost_storage storage = storage_for(&flash);
    struct ghost_state state;
    int status = boot(&state, seed, 7u, &storage, "fresh journal");
    const uint32_t emitted = status == 0 ? next_epoch(&state, seed) : UINT32_MAX;

    flash.fail_write = flash.writes + failing_write_delta;
    struct ghost_state interrupted;
    status = boot_during_cut(&interrupted, seed, &storage, &flash);
    check(status != 0, failure_label);

    flash.fail_write = 0u;
    struct ghost_state recovered;
    status = boot(&recovered, seed, 7u, &storage, "reboot after the cut");
    const uint32_t epoch = status == 0 ? next_epoch(&recovered, seed) : 0u;
    check_reboot(recovery_label, status, true, recovered.recovered, epoch, 48u,
                 UINT32_MAX);
    check(status == 0 && epoch > emitted,
          "torn journal record cannot cause epoch reuse");
}

static void test_corrupt_committed_record(void)
{
    trace_reset();
    const uint64_t seed = UINT64_C(0x0123456789abcdef);
    struct fake_flash flash;
    fake_flash_init(&flash);
    struct ghost_storage storage = storage_for(&flash);
    struct ghost_state first;
    struct ghost_state second;
    int status = boot(&first, seed, 7u, &storage, "fresh journal");
    status = status == 0 ? boot(&second, seed, 7u, &storage, "clean reboot")
                         : status;
    const uint32_t emitted = status == 0 ? next_epoch(&second, seed) : UINT32_MAX;

    check(status == 0 && flash.last_body_offset != UINT32_MAX,
          "test fixture located the newest committed record");
    if (status == 0 && flash.last_body_offset != UINT32_MAX) {
        flash.bytes[flash.last_body_offset + 16u] ^= 0x01u;
    }

    struct ghost_state recovered;
    status = boot(&recovered, seed, 7u, &storage, "reboot after a corrupted record");
    const uint32_t epoch = status == 0 ? next_epoch(&recovered, seed) : 0u;
    check_reboot("CRC corruption falls back and conservatively skips two leases",
                 status, true, recovered.recovered, epoch, 48u, UINT32_MAX);
    check(status == 0 && epoch > emitted,
          "corrupted newest record cannot cause epoch reuse");
}

static int fill_first_journal_page(struct fake_flash *flash,
                                   struct ghost_state *state, uint64_t seed)
{
    struct ghost_storage storage = storage_for(flash);
    int status = boot(state, seed, 7u, &storage, "fresh journal");
    for (uint32_t index = 0; status == 0 && index <= 1616u; ++index) {
        status = next_epoch(state, seed) == UINT32_MAX ? -1 : 0;
    }
    return status;
}

static void test_rollover_failure_recovery(void)
{
    trace_reset();
    const uint64_t seed = UINT64_C(0x0123456789abcdef);
    struct fake_flash torn;
    fake_flash_init(&torn);
    struct ghost_state state;
    int status = fill_first_journal_page(&torn, &state, seed);
    check_u32_ok(status, 102u, torn.body_writes,
              "fixture fills the first journal page exactly");

    struct ghost_storage storage = storage_for(&torn);
    torn.fail_write = torn.writes + 1u;
    struct ghost_state interrupted;
    status = boot_during_cut(&interrupted, seed, &storage, &torn);
    check(status != 0,
          "boot during the cut: torn body at page rollover aborts reservation");
    torn.fail_write = 0u;

    struct ghost_state recovered;
    status = boot(&recovered, seed, 7u, &storage, "reboot after the cut at page rollover");
    const uint32_t epoch = status == 0 ? next_epoch(&recovered, seed) : 0u;
    check_reboot("torn first record on the other page cannot reuse a lease", status,
                 false, recovered.recovered, epoch, 1664u, UINT32_MAX);

    struct fake_flash corrupt;
    fake_flash_init(&corrupt);
    status = fill_first_journal_page(&corrupt, &state, seed);
    storage = storage_for(&corrupt);
    struct ghost_state crossed;
    status = status == 0 ? boot(&crossed, seed, 7u, &storage, "page rollover")
                         : status;
    const uint32_t emitted = status == 0 ? next_epoch(&crossed, seed)
                                         : UINT32_MAX;
    check(status == 0 && corrupt.last_body_offset == GHOST_JOURNAL_PAGE_SIZE,
          "page rollover commits first record on the other page");
    if (status == 0) {
        corrupt.bytes[corrupt.last_body_offset + 16u] ^= 0x01u;
    }

    status = boot(&recovered, seed, 7u, &storage, "reboot after a corrupted record");
    const uint32_t after_corruption =
        status == 0 ? next_epoch(&recovered, seed) : 0u;
    if (emitted == UINT32_MAX) {
        /* The rollover boot above failed: there is no emitted epoch to compare with. */
        check(false, "corrupted rollover record falls back without epoch reuse");
    } else {
        check_reboot("corrupted rollover record falls back without epoch reuse", status,
                     false, recovered.recovered, after_corruption, 1664u, emitted);
    }
}

static void test_endurance(void)
{
    trace_reset();
    const uint64_t seed = UINT64_C(0x0123456789abcdef);
    struct fake_flash flash;
    fake_flash_init(&flash);
    struct ghost_storage storage = storage_for(&flash);
    struct ghost_state state;
    int status = boot(&state, seed, 7u, &storage, "fresh journal");
    uint32_t last = UINT32_MAX;
    for (uint32_t index = 0; status == 0 && index < 2000u; ++index) {
        last = next_epoch(&state, seed);
        status = last == UINT32_MAX ? -1 : 0;
    }

    check(status == 0 && last == 1999u,
          "2000 sequential payloads preserve exact ratchet ordering");
    check(status == 0 && flash.writes <= 252u,
          "2000 epochs need at most 252 flash writes");
    check_u32_ok(status, 1u, flash.erases,
              "two-page journal needs one erase across 2000 epochs");
    check(status == 0 && flash.body_writes == flash.commit_writes,
          "every durable record has exactly one final commit");
}

int main(void)
{
    static const struct {
        const char *area;
        void (*run)(void);
    } areas[] = {
        {"SipHash and wire contract", test_siphash_and_wire_contract},
        {"normal recovery and write budget",
         test_normal_recovery_and_budget},
    };

    for (size_t index = 0; index < sizeof(areas) / sizeof(areas[0]); ++index) {
        begin_area(areas[index].area);
        areas[index].run();
    }

    begin_area("torn writes");
    test_torn_write_recovery(
        1u, "boot during the cut: torn journal body aborts reservation",
        "reboot after the cut: torn body is ignored with conservative recovery");
    test_torn_write_recovery(
        2u, "boot during the cut: torn commit aborts reservation",
        "reboot after the cut: missing commit is ignored with conservative recovery");

    begin_area("corrupted record");
    test_corrupt_committed_record();

    begin_area("page rollover");
    test_rollover_failure_recovery();

    begin_area("endurance (2000 epochs)");
    test_endurance();

    print_area_summary();
    printf("PROTOCOL_CONTRACT_TESTS failures=%d\n", failures);
    return failures == 0 ? 0 : 1;
}