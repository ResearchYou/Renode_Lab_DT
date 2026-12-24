/* SkyPatch reference bootloader: boot-state journal, secure boot with trial attempts and
 * rollback, then jump to the verified slot application. */
#include <stdint.h>

#include "bl_hw.h"
#include "boot_state.h"
#include "ota_verify.h"
#include "sp_image.h"

#define ROLE_ADDR 0x080FC000u
#define BOOT_TIME_ADDR 0x08010000u
#define BOOT_TIME_MAGIC 0x53504254u

static uint8_t station_id(void)
{
    return (uint8_t)(*(const volatile uint32_t *)(uintptr_t)ROLE_ADDR & 0xFFu);
}

static int ts_enabled(void)
{
    uint8_t id = station_id();

    return id >= 1u && id <= 3u;
}

static uint32_t bl_abs_us(void)
{
    uint32_t magic = *(const volatile uint32_t *)(uintptr_t)BOOT_TIME_ADDR;
    uint32_t base = *(const volatile uint32_t *)(uintptr_t)(BOOT_TIME_ADDR + 4u);
    uint32_t rel = bl_time_us();

    return (magic == BOOT_TIME_MAGIC) ? (uint32_t)(base + rel) : rel;
}

static uint32_t slot_header_version(uint8_t slot)
{
    uint32_t base = sp_slot_base(slot);

    return *(const volatile uint32_t *)(uintptr_t)(base + 0x08u);
}

static void log_ts_rollback(uint8_t from, uint8_t to, uint32_t ver, uint8_t attempts,
                            uint8_t image_id)
{
    if (ts_enabled()) {
        bl_printf("TS t=%u ROLLBACK st=%u from=%u to=%u ver=%u attempts=%u id=%u\n",
                  bl_abs_us(), (unsigned)station_id(), (unsigned)from, (unsigned)to,
                  (unsigned)ver, (unsigned)attempts, (unsigned)image_id);
    }
}

struct bl_flash_ctx {
    int unused;
};

static int ops_read(void *ctx, uint8_t page, uint32_t off, uint8_t *buf, size_t len)
{
    (void)ctx;
    return bl_flash_read(page, off, buf, len);
}

static int ops_program(void *ctx, uint8_t page, uint32_t off, const uint8_t *data, size_t len)
{
    (void)ctx;
    return bl_flash_program(page, off, data, len);
}

static int ops_erase(void *ctx, uint8_t page)
{
    (void)ctx;
    bl_printf("BL erase page=%u\n", (unsigned)page);
    if (ts_enabled()) {
        bl_printf("TS t=%u ERASE st=%u sector=%u\n", bl_abs_us(), (unsigned)station_id(),
                  (unsigned)(page == 0u ? 1u : 2u));
    }
    return bl_flash_erase_page(page);
}

static void ops_before_commit(void *ctx)
{
    (void)ctx;
#ifdef SP_TORN_PROBE
    uint32_t t0;

    bl_puts("BL torn_probe\n");
    /* Give the probe driver time to cut power between the body and commit programs. */
    t0 = bl_time_us();
    while ((uint32_t)(bl_time_us() - t0) < 50000u) {
    }
#endif
}

static const char *slot_name(uint8_t slot)
{
    return slot == 0u ? "A" : "B";
}

static const char *pending_name(uint8_t pending)
{
    if (pending == 0u) {
        return "A";
    }
    if (pending == 1u) {
        return "B";
    }
    return "-";
}

static void verify_and_log(uint8_t slot, uint32_t min_counter, struct ota_verify_result *res)
{
    uint32_t t_log;

    (void)ota_verify_slot(slot, min_counter, res);
    t_log = bl_time_us();
    bl_printf("BL t_us=%u verify slot=%s rc=%d sha_us=%u sig_us=%u\n", t_log,
              slot_name(slot), res->rc, res->sha_us, res->sig_us);
}

static int write_state(const struct sp_boot_flash_ops *ops, struct sp_boot_state *st,
                       uint8_t active, uint8_t pending, uint8_t trial, uint8_t attempts,
                       uint32_t counter)
{
    struct sp_journal_record rec;

    rec.magic = SP_JOURNAL_MAGIC;
    rec.generation = 0u;
    rec.active_slot = active;
    rec.pending_slot = pending;
    rec.trial = trial;
    rec.attempts = attempts;
    rec.security_counter = counter;
    rec.ota_image_id = st->ota_image_id;
    rec.ota_progress = st->ota_progress;
    rec.crc32 = 0u;
    return sp_boot_state_append(ops, st, &rec);
}

static void jump_slot(uint8_t slot, uint8_t trial, const struct ota_verify_result *res,
                      const struct sp_boot_state *st) __attribute__((noreturn));
static void jump_slot(uint8_t slot, uint8_t trial, const struct ota_verify_result *res,
                      const struct sp_boot_state *st)
{
    if (ts_enabled()) {
        bl_printf("TS t=%u BOOT st=%u ver=%u slot=%u trial=%u attempts=%u id=%u\n",
                  bl_abs_us(), (unsigned)station_id(), (unsigned)res->image_version,
                  (unsigned)slot, (unsigned)trial, (unsigned)st->attempts,
                  (unsigned)st->ota_image_id);
    }
    bl_printf("BL jump slot=%s trial=%u\n", slot_name(slot), (unsigned)trial);
    jump_to(res->load_address);
}

static void halt(const char *reason) __attribute__((noreturn));
static void halt(const char *reason)
{
    if (ts_enabled()) {
        bl_printf("TS t=%u BOOT_HALT st=%u reason=%s\n", bl_abs_us(), (unsigned)station_id(),
                  reason);
    }
    bl_puts("BOOT_HALT\n");
    bl_halt();
}

/* Verify and boot the active slot; if it fails, try the other slot and persist it active. */
static void boot_with_fallback(const struct sp_boot_flash_ops *ops, struct sp_boot_state *st,
                               uint8_t slot)
{
    struct ota_verify_result res;

    verify_and_log(slot, st->security_counter, &res);
    if (res.rc == OTA_RESULT_OK) {
        jump_slot(slot, 0u, &res, st);
    }
    {
        uint8_t other = (uint8_t)(slot ^ 1u);

        verify_and_log(other, st->security_counter, &res);
        if (res.rc == OTA_RESULT_OK) {
            if (write_state(ops, st, other, SP_BOOT_PENDING_NONE, 0u, 0u,
                            res.security_counter) != 0) {
                halt("journal");
            }
            log_ts_rollback(slot, other, res.image_version, 0u, st->ota_image_id);
            bl_puts("BL ROLLBACK reason=active_bad\n");
            jump_slot(other, 0u, &res, st);
        }
    }
    halt("no_bootable");
}

int main(void)
{
    struct sp_boot_flash_ops ops = {
        .read = ops_read,
        .program = ops_program,
        .erase_page = ops_erase,
        .before_commit = ops_before_commit,
        .ctx = 0,
    };
    struct sp_boot_state st;
    uint8_t trial_pending;

    bl_hw_init();
    if (sp_boot_state_load(&ops, &st) != 0) {
        halt("journal");
    }
    bl_printf("BL t_us=%u state gen=%u active=%s pending=%s trial=%u attempts=%u counter=%u\n",
              bl_time_us(), (unsigned)(st.valid ? st.generation : 0u), slot_name(st.active_slot),
              pending_name(st.pending_slot), (unsigned)st.trial, (unsigned)st.attempts,
              (unsigned)st.security_counter);
    trial_pending = (uint8_t)(st.trial != 0u && st.pending_slot <= 1u &&
                              st.pending_slot != st.active_slot);
    if (!trial_pending) {
        boot_with_fallback(&ops, &st, st.active_slot);
    }
    /* Trial boot of st.pending_slot. */
    if (st.attempts >= 3u) {
        uint8_t failed = st.pending_slot;
        uint8_t attempts = st.attempts;
        uint32_t active_ver = slot_header_version(st.active_slot);

        if (write_state(&ops, &st, st.active_slot, SP_BOOT_PENDING_NONE, 0u, 0u,
                        st.security_counter) != 0) {
            halt("journal");
        }
        log_ts_rollback(failed, st.active_slot, active_ver, attempts, st.ota_image_id);
        bl_puts("BL ROLLBACK reason=attempts\n");
        boot_with_fallback(&ops, &st, st.active_slot);
    }
    {
        uint8_t pending = st.pending_slot;
        struct ota_verify_result res;

        verify_and_log(pending, st.security_counter, &res);
        if (res.rc == OTA_RESULT_DOWNGRADE) {
            uint8_t failed = pending;
            uint8_t attempts = st.attempts;
            uint32_t active_ver = slot_header_version(st.active_slot);

            if (write_state(&ops, &st, st.active_slot, SP_BOOT_PENDING_NONE, 0u, 0u,
                            st.security_counter) != 0) {
                halt("journal");
            }
            log_ts_rollback(failed, st.active_slot, active_ver, attempts, st.ota_image_id);
            bl_puts("BL ROLLBACK reason=downgrade\n");
            boot_with_fallback(&ops, &st, st.active_slot);
        }
        if (res.rc != OTA_RESULT_OK) {
            uint8_t failed = pending;
            uint8_t attempts = st.attempts;
            uint32_t active_ver = slot_header_version(st.active_slot);

            if (write_state(&ops, &st, st.active_slot, SP_BOOT_PENDING_NONE, 0u, 0u,
                            st.security_counter) != 0) {
                halt("journal");
            }
            log_ts_rollback(failed, st.active_slot, active_ver, attempts, st.ota_image_id);
            bl_printf("BL ROLLBACK reason=verify rc=%d\n", res.rc);
            boot_with_fallback(&ops, &st, st.active_slot);
        }
        {
            uint8_t next_attempt = (uint8_t)(st.attempts + 1u);

            if (write_state(&ops, &st, st.active_slot, pending, 1u, next_attempt,
                            st.security_counter) != 0) {
                halt("journal");
            }
            bl_printf("BL attempt gen=%u attempts=%u\n", (unsigned)st.generation,
                      (unsigned)next_attempt);
        }
        jump_slot(pending, 1u, &res, &st);
    }
}