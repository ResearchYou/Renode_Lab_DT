/* Host tests for reference/station/bootloader/boot_state.c (RAM-backed flash fake).
 *
 * usage: boot_state_host suite | torn <cut 0..27>
 * The fake flash can only clear bits and reports any program over a non-0xFF byte.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "boot_state.h"
#include "sp_journal.h"

#define PAGE_SIZE SP_JOURNAL_PAGE_SIZE
#define REC_SIZE SP_JOURNAL_RECORD_SIZE

struct fake_flash {
    uint8_t page[2][PAGE_SIZE];
    int erase_count[2];
    int violation;
    int powered_off;
    long cut_remaining; /* >=0: cut after this many more programmed bytes; -1 no cut */
    int cut_after_erase;
};

static int fk_read(void *ctx, uint8_t p, uint32_t off, uint8_t *buf, size_t len)
{
    struct fake_flash *f = ctx;

    if (f->powered_off || p > 1u || off + len > PAGE_SIZE) {
        return -1;
    }
    memcpy(buf, &f->page[p][off], len);
    return 0;
}

static int fk_program(void *ctx, uint8_t p, uint32_t off, const uint8_t *data, size_t len)
{
    struct fake_flash *f = ctx;
    size_t n = len;

    if (f->powered_off || p > 1u || off + len > PAGE_SIZE) {
        return -1;
    }
    if (f->cut_remaining == 0) {
        f->powered_off = 1;
        return -1;
    }
    if (f->cut_remaining > 0 && (long)n > f->cut_remaining) {
        n = (size_t)f->cut_remaining;
    }
    for (size_t i = 0; i < n; i++) {
        uint8_t old = f->page[p][off + i];
        uint8_t in = data[i];

        if (old != 0xFFu) {
            f->violation = 1; /* write over non-erased bytes */
        }
        if ((in & (uint8_t)~old) != 0) {
            f->violation = 1; /* tries to program 0 -> 1 */
        }
        f->page[p][off + i] = (uint8_t)(old & in);
    }
    if (f->cut_remaining > 0) {
        f->cut_remaining -= (long)n;
        if (f->cut_remaining == 0) {
            f->powered_off = 1;
            return -1;
        }
    }
    return 0;
}

static int fk_erase(void *ctx, uint8_t p)
{
    struct fake_flash *f = ctx;

    if (f->powered_off || p > 1u) {
        return -1;
    }
    memset(f->page[p], 0xFF, PAGE_SIZE);
    f->erase_count[p]++;
    if (f->cut_after_erase) {
        f->cut_after_erase = 0;
        f->powered_off = 1;
    }
    return 0;
}

static struct sp_boot_flash_ops make_ops(struct fake_flash *f)
{
    struct sp_boot_flash_ops ops = {
        .read = fk_read,
        .program = fk_program,
        .erase_page = fk_erase,
        .before_commit = 0,
        .ctx = f,
    };
    return ops;
}

static void fake_init(struct fake_flash *f)
{
    memset(f, 0, sizeof(*f));
    memset(f->page, 0xFF, sizeof(f->page));
    f->cut_remaining = -1;
}

static void put_record(uint8_t *page, int idx, uint32_t gen, uint8_t active, uint8_t pending,
                       uint8_t trial, uint8_t attempts, uint32_t counter)
{
    struct sp_journal_record r = {
        .magic = SP_JOURNAL_MAGIC, .generation = gen, .active_slot = active,
        .pending_slot = pending, .trial = trial, .attempts = attempts,
        .security_counter = counter, .ota_image_id = 0, .ota_progress = 0, .crc32 = 0,
    };
    sp_journal_pack(&r, &page[(size_t)idx * REC_SIZE]);
}

static struct sp_journal_record rec_fields(uint8_t active, uint8_t pending, uint8_t trial,
                                           uint8_t attempts, uint32_t counter)
{
    struct sp_journal_record r;

    memset(&r, 0, sizeof(r));
    r.active_slot = active;
    r.pending_slot = pending;
    r.trial = trial;
    r.attempts = attempts;
    r.security_counter = counter;
    return r;
}

static int failures;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); failures++; } } while (0)

static void test_empty_append(void)
{
    struct fake_flash f;
    struct sp_boot_state st;
    struct sp_boot_flash_ops ops;
    struct sp_journal_record r;
    uint8_t raw[REC_SIZE], expect[REC_SIZE];

    fake_init(&f);
    ops = make_ops(&f);
    CHECK(sp_boot_state_load(&ops, &st) == 0);
    CHECK(st.valid == 0 && st.active_slot == 0 && st.security_counter == 1 && st.trial == 0 &&
          st.attempts == 0);
    r = rec_fields(0, 1, 1, 0, 1);
    CHECK(sp_boot_state_append(&ops, &st, &r) == 0);
    CHECK(st.valid == 1 && st.generation == 1 && st.page == 0 && st.next_index == 1);
    CHECK(!f.violation);
    sp_journal_pack(&r, expect);
    memcpy(raw, &f.page[0][0], REC_SIZE);
    CHECK(memcmp(raw, expect, REC_SIZE) == 0);
    r = rec_fields(0, 1, 1, 1, 1);
    CHECK(sp_boot_state_append(&ops, &st, &r) == 0);
    CHECK(st.generation == 2 && st.page == 0 && st.next_index == 2);
    CHECK(sp_boot_state_load(&ops, &st) == 0);
    CHECK(st.valid && st.generation == 2 && st.attempts == 1 && st.page == 0);
    CHECK(f.erase_count[0] == 0 && f.erase_count[1] == 0 && !f.violation);
}

static void test_full_page_move(void)
{
    struct fake_flash f;
    struct sp_boot_state st;
    struct sp_boot_flash_ops ops;
    struct sp_journal_record r;

    fake_init(&f);
    for (int i = 0; i < (int)SP_BOOT_MAX_RECORDS; i++) {
        put_record(f.page[0], i, (uint32_t)(i + 1), 0, 0, 0, 0, 1);
    }
    ops = make_ops(&f);
    CHECK(sp_boot_state_load(&ops, &st) == 0);
    CHECK(st.valid && st.generation == SP_BOOT_MAX_RECORDS && st.page == 0);
    r = rec_fields(0, 1, 1, 1, 1);
    CHECK(sp_boot_state_append(&ops, &st, &r) == 0);
    CHECK(st.generation == SP_BOOT_MAX_RECORDS + 1 && st.page == 1 && st.next_index == 1);
    CHECK(f.erase_count[1] == 1 && f.erase_count[0] == 0 && !f.violation);
    CHECK(sp_journal_valid(&f.page[1][0], REC_SIZE));
    CHECK(sp_journal_valid(&f.page[0][0], REC_SIZE));
    CHECK(sp_boot_state_load(&ops, &st) == 0);
    CHECK(st.generation == SP_BOOT_MAX_RECORDS + 1 && st.page == 1);
}

static void test_newer_either_page(void)
{
    struct fake_flash f;
    struct sp_boot_state st;
    struct sp_boot_flash_ops ops;

    fake_init(&f);
    put_record(f.page[0], 0, 5, 0, 0, 0, 0, 1);
    put_record(f.page[1], 0, 9, 1, 0, 0, 0, 2);
    ops = make_ops(&f);
    CHECK(sp_boot_state_load(&ops, &st) == 0);
    CHECK(st.valid && st.generation == 9 && st.active_slot == 1 && st.page == 1);

    fake_init(&f);
    put_record(f.page[0], 0, 9, 1, 0, 0, 0, 2);
    put_record(f.page[1], 0, 5, 0, 0, 0, 0, 1);
    ops = make_ops(&f);
    CHECK(sp_boot_state_load(&ops, &st) == 0);
    CHECK(st.valid && st.generation == 9 && st.active_slot == 1 && st.page == 0);
}

static void test_cut_between_erase_and_first_record(void)
{
    struct fake_flash f;
    struct sp_boot_state st;
    struct sp_boot_flash_ops ops;
    struct sp_journal_record r;

    fake_init(&f);
    for (int i = 0; i < (int)SP_BOOT_MAX_RECORDS; i++) {
        put_record(f.page[0], i, (uint32_t)(i + 1), 0, 0, 0, 0, 1);
    }
    put_record(f.page[1], 0, 3, 1, 0, 0, 0, 1); /* older valid record on the other page */
    ops = make_ops(&f);
    CHECK(sp_boot_state_load(&ops, &st) == 0);
    CHECK(st.generation == SP_BOOT_MAX_RECORDS && st.page == 0);
    f.cut_after_erase = 1;
    r = rec_fields(0, 1, 1, 1, 1);
    CHECK(sp_boot_state_append(&ops, &st, &r) != 0);
    CHECK(f.erase_count[1] == 1);
    /* power restored: page 0 still holds the only valid state, page 1 is blank */
    f.powered_off = 0;
    CHECK(sp_boot_state_load(&ops, &st) == 0);
    CHECK(st.valid && st.generation == SP_BOOT_MAX_RECORDS && st.page == 0);
    r = rec_fields(0, 1, 1, 1, 1);
    CHECK(sp_boot_state_append(&ops, &st, &r) == 0);
    CHECK(st.generation == SP_BOOT_MAX_RECORDS + 1 && st.page == 1);
    CHECK(f.erase_count[1] == 2 && !f.violation);
}

static void test_torn_cut(int cut)
{
    struct fake_flash f;
    struct sp_boot_state st;
    struct sp_boot_flash_ops ops;
    struct sp_journal_record r;

    fake_init(&f);
    put_record(f.page[0], 0, 1, 0, 1, 1, 0, 1);
    ops = make_ops(&f);
    CHECK(sp_boot_state_load(&ops, &st) == 0);
    CHECK(st.valid && st.generation == 1);
    f.cut_remaining = cut;
    r = rec_fields(0, 1, 1, 1, 1);
    CHECK(sp_boot_state_append(&ops, &st, &r) != 0);
    CHECK(!f.violation);
    f.powered_off = 0;
    f.cut_remaining = -1;
    CHECK(sp_boot_state_load(&ops, &st) == 0);
    CHECK(st.valid && st.generation == 1 && st.active_slot == 0 && st.pending_slot == 1 &&
          st.trial == 1 && st.attempts == 0);
    if (cut >= 1) {
        CHECK(st.page_dirty == 1);
        CHECK(!sp_journal_valid(&f.page[0][REC_SIZE], REC_SIZE));
        r = rec_fields(0, 1, 1, 1, 1);
        CHECK(sp_boot_state_append(&ops, &st, &r) == 0);
        CHECK(st.generation == 2 && st.page == 1 && st.attempts == 1);
        CHECK(f.erase_count[1] == 1 && f.erase_count[0] == 0 && !f.violation);
    } else {
        CHECK(st.page_dirty == 0);
        r = rec_fields(0, 1, 1, 1, 1);
        CHECK(sp_boot_state_append(&ops, &st, &r) == 0);
        CHECK(st.generation == 2 && st.page == 0 && st.attempts == 1);
        CHECK(f.erase_count[0] == 0 && f.erase_count[1] == 0 && !f.violation);
    }
}

int main(int argc, char **argv)
{
    if (argc >= 3 && strcmp(argv[1], "torn") == 0) {
        test_torn_cut(atoi(argv[2]));
        return failures == 0 ? 0 : 1;
    }
    test_empty_append();
    test_full_page_move();
    test_newer_either_page();
    test_cut_between_erase_and_first_record();
    return failures == 0 ? 0 : 1;
}