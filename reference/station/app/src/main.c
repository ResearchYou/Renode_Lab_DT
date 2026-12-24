/* SkyPatch reference station application: boot-state journal, OTA agent over the radio,
 * trial health confirm and power-cut-safe reset. */
#include <stdint.h>
#include <stdbool.h>
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/linker/section_tags.h>

#include "boot_state.h"
#include "health.h"
#include "ota_agent.h"
#include "radio.h"
#include "sp_frame.h"
#include "sp_image.h"

#ifndef APP_SLOT_ID
#define APP_SLOT_ID 0
#endif

#define ROLE_ADDR 0x080FC000u
#define HELLO_PERIOD_US 5000000u

static __noinit uint32_t ram_magic;
static __noinit uint32_t ram_boot_count;

#ifdef SP_APP_BAD
__attribute__((used)) const char sp_bad_marker[] = "SPMARK- HEALTH=bad";
#endif

#ifndef SP_PART_A
static uint16_t running_version_major;
static uint32_t running_counter;
static uint8_t self_id;

static void send_hello(void)
{
    struct sp_hello h = {
        .version = (uint16_t)(running_version_major & 0xFFFFu),
        .slot = (uint8_t)APP_SLOT_ID,
        .reset_reason = 0,
        .boot_count = 1,
        .security_counter = running_counter,
    };
    uint8_t payload[SP_HELLO_LEN];

    sp_hello_pack(&h, payload);
    radio_queue_frame(SP_ADDR_GATEWAY, SP_T_HELLO, payload, sizeof(payload));
}
#endif

int main(void)
{
    const uint8_t slot = (uint8_t)APP_SLOT_ID;
    uint32_t slot_base = (slot == 0u) ? SP_SLOT_A_BASE : SP_SLOT_B_BASE;
    uint32_t version = *(const volatile uint32_t *)(uintptr_t)(slot_base + 0x08u);
    uint32_t image_counter = *(const volatile uint32_t *)(uintptr_t)(slot_base + 0x0Cu);
    const struct sp_boot_flash_ops *ops = health_flash_ops();
    struct sp_boot_state *st = &g_boot_state;
    uint32_t raw_word = ram_magic;

    if (ram_magic == 0x5AFE5AFEu) {
        ram_boot_count++;
    } else {
        ram_magic = 0x5AFE5AFEu;
        ram_boot_count = 1u;
    }
    printk("APP ram_raw=%08x ram_boot=%u\n", (unsigned)raw_word, (unsigned)ram_boot_count);
    if (sp_boot_state_load(ops, st) != 0) {
        memset(st, 0, sizeof(*st));
        sp_boot_state_factory(st);
    }
    printk("APP slot=%c version=%u trial=%u attempts=%u\n", slot == 0u ? 'A' : 'B',
           (unsigned)version, (unsigned)st->trial, (unsigned)st->attempts);

#ifdef SP_PART_A
    (void)version;
#ifdef SP_APP_BAD
    k_sleep(K_MSEC(3000));
    printk("APP BAD_REQ slot=%c version=%u\n", slot == 0u ? 'A' : 'B', (unsigned)version);
    health_request_reset("bad");
#else
    if (st->trial != 0u && st->pending_slot == slot) {
        k_sleep(K_MSEC(2000));
        (void)health_confirm(slot, version, image_counter, st);
    }
#endif
    while (true) {
        k_sleep(K_SECONDS(1));
    }
#else
    (void)version;
    (void)image_counter;
    self_id = (uint8_t)(*(const volatile uint32_t *)(uintptr_t)ROLE_ADDR & 0xFFu);
    if (self_id == 0u || self_id > 3u) {
        self_id = 1u;
    }
    running_version_major = (uint16_t)(version >> 16);
    running_counter = image_counter;
    radio_init();
    ota_agent_init();
    health_start();
    {
        struct sp_frame f;
        uint64_t next_hello = radio_now_us() + 300000u;
#ifdef SP_APP_BAD
        bool bad_req = false;
#endif

        while (true) {
            uint64_t now = radio_now_us();
            uint64_t wake = next_hello;
            uint64_t radio_wake = radio_next_deadline_us(now);
            uint64_t ota_wake = ota_agent_next_deadline_us(now);

            if (radio_wake < wake) {
                wake = radio_wake;
            }
            if (ota_wake < wake) {
                wake = ota_wake;
            }
            if (wake > now) {
                uint64_t d = wake - now;

                if (d > 1000000u) {
                    d = 1000000u;
                }
                k_sleep(K_USEC(d));
            } else {
                k_sleep(K_NO_WAIT);
            }
            now = radio_now_us();
            while (radio_poll_frame(&f)) {
                if (f.dst != self_id && f.dst != SP_ADDR_BROADCAST) {
                    continue;
                }
                if (f.type == SP_T_STATUS) {
                    health_on_status();
                    send_hello();
                } else {
                    ota_agent_handle_frame(&f);
                }
            }
#ifndef SP_APP_BAD
            health_poll((uint32_t)k_uptime_get());
            ota_agent_poll(now);
#else
            ota_agent_poll(now);
            if (!bad_req && k_uptime_get() >= 3000) {
                bad_req = true;
                printk("APP BAD_REQ slot=%c version=%u\n", slot == 0u ? 'A' : 'B',
                       (unsigned)version);
                health_request_reset("bad");
            }
#endif
            if (now >= next_hello && !radio_tx_pending()) {
                send_hello();
                next_hello = now + HELLO_PERIOD_US;
            }
            radio_tx_maybe(now);
        }
    }
#endif
    return 0;
}