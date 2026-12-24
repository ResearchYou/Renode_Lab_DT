/* SkyPatch reference app health check (SPEC section 5 item 5) and shared flash state. */
#include "health.h"

#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/flash.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/reboot.h>

#include "radio.h"
#include "sp_image.h"

#define FLASH_JOURNAL_PAGE0 0x4000u
#define FLASH_JOURNAL_PAGE1 0x8000u
#define FLASH_JOURNAL_PAGE_SIZE 0x4000u
#define FLASH_TIME_OFF 0x10000u
#define FLASH_TIME_SIZE 0x10000u
#define TIME_MAGIC 0x53504254u

#ifndef APP_SLOT_ID
#define APP_SLOT_ID 0
#endif

static const struct device *const flash_dev =
    DEVICE_DT_GET(DT_CHOSEN(zephyr_flash_controller));

struct sp_boot_state g_boot_state;
static volatile bool sensor_ready;
static volatile bool status_seen;
static bool confirmed;
static uint32_t g_image_counter;
static uint32_t g_version;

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
#ifndef SP_PART_A
    printk("TS t=%u ERASE st=%u sector=%u\n", (unsigned)app_ts_now_us(),
           (unsigned)(*(const volatile uint32_t *)0x080FC000u & 0xFFu),
           (unsigned)((page == 0u) ? 1u : 2u));
#else
    printk("APP erase page=%u\n", (unsigned)page);
#endif
    return flash_erase(flash_dev, base, FLASH_JOURNAL_PAGE_SIZE) == 0 ? 0 : -1;
}

int app_flash_erase_slot(uint8_t slot)
{
    return flash_erase(flash_dev, slot == 0u ? 0x20000u : 0x40000u, 0x20000u) == 0 ? 0 : -1;
}

int app_flash_read_slot(uint8_t slot, uint32_t off, uint8_t *buf, size_t len)
{
    if (slot > 1u || off + len > 0x20000u) {
        return -1;
    }
    return flash_read(flash_dev, (slot == 0u ? 0x20000u : 0x40000u) + off, buf, len) == 0 ? 0
                                                                                            : -1;
}

int app_flash_write_slot(uint8_t slot, uint32_t off, const uint8_t *data, size_t len)
{
    if (slot > 1u || off + len > 0x20000u) {
        return -1;
    }
    return flash_write(flash_dev, (slot == 0u ? 0x20000u : 0x40000u) + off, data, len) == 0
               ? 0
               : -1;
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

uint32_t app_ts_now_us(void)
{
    uint32_t magic = *(const volatile uint32_t *)(uintptr_t)0x08010000u;
    uint32_t base = *(const volatile uint32_t *)(uintptr_t)0x08010004u;

    if (magic != TIME_MAGIC) {
        base = 0u;
    }
    return base + (uint32_t)k_uptime_get() * 1000u;
}

int app_state_record(uint8_t active, uint8_t pending, uint8_t trial, uint8_t attempts,
                     uint32_t counter, uint8_t image_id, uint32_t progress)
{
    struct sp_journal_record rec;

    rec.magic = SP_JOURNAL_MAGIC;
    rec.generation = 0u;
    rec.active_slot = active;
    rec.pending_slot = pending;
    rec.trial = trial;
    rec.attempts = attempts;
    rec.security_counter = counter;
    rec.ota_image_id = image_id;
    rec.ota_progress = progress;
    rec.crc32 = 0u;
    return sp_boot_state_append(&g_ops, &g_boot_state, &rec);
}

int health_confirm(uint8_t slot, uint32_t version, uint32_t image_counter,
                   const struct sp_boot_state *st)
{
    (void)st;
    if (app_state_record(slot, SP_BOOT_PENDING_NONE, 0u, 0u, image_counter,
                         g_boot_state.ota_image_id, g_boot_state.ota_progress) != 0) {
        printk("APP CONFIRM_FAIL rc=-1\n");
        return -1;
    }
    printk("APP CONFIRMED slot=%c version=%u counter=%u\n", slot == 0u ? 'A' : 'B',
           (unsigned)version, (unsigned)image_counter);
    confirmed = true;
    return 0;
}

static void sensor_thread(void *a, void *b, void *c)
{
    ARG_UNUSED(a);
    ARG_UNUSED(b);
    ARG_UNUSED(c);
    k_sleep(K_MSEC(1000));
    sensor_ready = true;
    printk("APP sensor=ok\n");
}

K_THREAD_STACK_DEFINE(sensor_stack, 1024);
static struct k_thread sensor_tid;

void health_start(void)
{
    sensor_ready = false;
    status_seen = false;
    confirmed = false;
    g_image_counter = *(const volatile uint32_t *)(uintptr_t)(
        (APP_SLOT_ID == 0 ? SP_SLOT_A_BASE : SP_SLOT_B_BASE) + 0x0Cu);
    g_version = *(const volatile uint32_t *)(uintptr_t)(
        (APP_SLOT_ID == 0 ? SP_SLOT_A_BASE : SP_SLOT_B_BASE) + 0x08u);
    k_thread_create(&sensor_tid, sensor_stack, K_THREAD_STACK_SIZEOF(sensor_stack),
                    sensor_thread, NULL, NULL, NULL, K_PRIO_PREEMPT(4), 0, K_NO_WAIT);
}

void health_on_status(void)
{
    status_seen = true;
}

bool health_trial_confirmed(void)
{
    return confirmed;
}

void health_poll(uint32_t uptime_ms)
{
    const uint8_t slot = (uint8_t)APP_SLOT_ID;

    if (confirmed) {
        return;
    }
    if (g_boot_state.trial != 0u && g_boot_state.pending_slot == slot) {
        if (sensor_ready && status_seen) {
            (void)health_confirm(slot, g_version, g_image_counter, &g_boot_state);
            if (confirmed) {
                struct sp_confirmed c = {
                    .version = (uint16_t)(g_version >> 16),
                    .slot = slot,
                    .image_id = g_boot_state.ota_image_id,
                };
                uint8_t payload[SP_CONFIRMED_LEN];
                uint32_t sec = (g_version >> 16);

                sp_confirmed_pack(&c, payload);
                radio_queue_frame(SP_ADDR_GATEWAY, SP_T_CONFIRMED, payload, sizeof(payload));
                printk("TS t=%u CONFIRMED st=%u ver=%u slot=%u id=%u\n",
                       (unsigned)app_ts_now_us(),
                       (unsigned)(*(const volatile uint32_t *)0x080FC000u & 0xFFu),
                       (unsigned)sec, slot, g_boot_state.ota_image_id);
            }
        } else if (uptime_ms >= 20000u) {
            health_request_reset("trial-timeout");
        }
    }
}

static void save_time_base(void)
{
    uint8_t buf[8];
    uint32_t magic = TIME_MAGIC;
    uint32_t base = app_ts_now_us() + 1000u;

    memcpy(&buf[0], &magic, 4);
    memcpy(&buf[4], &base, 4);
    if (flash_erase(flash_dev, FLASH_TIME_OFF, FLASH_TIME_SIZE) == 0) {
        (void)flash_write(flash_dev, FLASH_TIME_OFF, buf, sizeof(buf));
    }
}

void health_request_reset(const char *reason)
{
    printk("APP REBOOT_REQ reason=%s\n", reason);
    save_time_base();
    sys_reboot(SYS_REBOOT_COLD);
    printk("APP REBOOT_FAIL reason=%s\n", reason);
    (void)irq_lock();
    for (;;) {
        __asm__ volatile("wfi");
    }
}