/* SkyPatch reference app health check (SPEC section 5 item 5). Part A: trial confirm and the
 * bad image's reset request; the sensor and STATUS? gate is added in Part B. */
#include "health.h"

#include <zephyr/device.h>
#include <zephyr/drivers/flash.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/reboot.h>

#define FLASH_JOURNAL_PAGE0 0x4000u
#define FLASH_JOURNAL_PAGE1 0x8000u
#define FLASH_JOURNAL_PAGE_SIZE 0x4000u

static const struct device *const flash_dev =
    DEVICE_DT_GET(DT_CHOSEN(zephyr_flash_controller));

static int flash_ops_read(void *ctx, uint8_t page, uint32_t off, uint8_t *buf, size_t len)
{
    uint32_t base = (page == 0u) ? FLASH_JOURNAL_PAGE0 : FLASH_JOURNAL_PAGE1;

    (void)ctx;
    if (page > 1u || off + len > FLASH_JOURNAL_PAGE_SIZE) {
        return -1;
    }
    return flash_read(flash_dev, base + off, buf, len) == 0 ? 0 : -1;
}

static int flash_ops_program(void *ctx, uint8_t page, uint32_t off, const uint8_t *data,
                             size_t len)
{
    uint32_t base = (page == 0u) ? FLASH_JOURNAL_PAGE0 : FLASH_JOURNAL_PAGE1;

    (void)ctx;
    if (page > 1u || off + len > FLASH_JOURNAL_PAGE_SIZE) {
        return -1;
    }
    return flash_write(flash_dev, base + off, data, len) == 0 ? 0 : -1;
}

static int flash_ops_erase(void *ctx, uint8_t page)
{
    uint32_t base = (page == 0u) ? FLASH_JOURNAL_PAGE0 : FLASH_JOURNAL_PAGE1;

    (void)ctx;
    if (page > 1u) {
        return -1;
    }
    printk("APP erase page=%u\n", (unsigned)page);
    return flash_erase(flash_dev, base, FLASH_JOURNAL_PAGE_SIZE) == 0 ? 0 : -1;
}

static const struct sp_boot_flash_ops g_ops = {
    .read = flash_ops_read,
    .program = flash_ops_program,
    .erase_page = flash_ops_erase,
    .before_commit = 0,
    .ctx = 0,
};

const struct sp_boot_flash_ops *health_flash_ops(void)
{
    return &g_ops;
}

int health_confirm(uint8_t slot, uint32_t version, uint32_t image_counter,
                   const struct sp_boot_state *st)
{
    struct sp_boot_state copy = *st;
    struct sp_journal_record rec;
    uint8_t page_before = copy.page;
    uint16_t idx_before = copy.next_index;

    rec.magic = SP_JOURNAL_MAGIC;
    rec.generation = 0u;
    rec.active_slot = slot;
    rec.pending_slot = SP_BOOT_PENDING_NONE;
    rec.trial = 0u;
    rec.attempts = 0u;
    rec.security_counter = image_counter;
    rec.ota_image_id = copy.ota_image_id;
    rec.ota_progress = copy.ota_progress;
    rec.crc32 = 0u;
    if (sp_boot_state_append(&g_ops, &copy, &rec) != 0) {
        printk("APP CONFIRM_FAIL rc=-1\n");
        return -1;
    }
    if (copy.page != page_before || copy.next_index != idx_before + 1u) {
        /* page move already logged by the erase op */
    }
    printk("APP CONFIRMED slot=%c version=%u counter=%u\n", slot == 0u ? 'A' : 'B',
           (unsigned)version, (unsigned)image_counter);
    return 0;
}

void health_request_reset(const char *reason)
{
    printk("APP REBOOT_REQ reason=%s\n", reason);
    sys_reboot(SYS_REBOOT_COLD);
    /* Fallback when SYSRESETREQ does not restart this board: wait with interrupts off so the
     * driver's line hook can reset the station. */
    printk("APP REBOOT_FAIL reason=%s\n", reason);
    (void)irq_lock();
    for (;;) {
        __asm__ volatile("wfi");
    }
}
