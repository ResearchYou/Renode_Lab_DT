/* SkyPatch reference station application (Part A: boot-state journal, trial confirm, bad
 * image reset). The radio update agent is added in Part B. */
#include <stdint.h>
#include <stdbool.h>
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/linker/section_tags.h>

#include "boot_state.h"
#include "health.h"
#include "sp_image.h"

#ifndef APP_SLOT_ID
#define APP_SLOT_ID 0
#endif

static __noinit uint32_t ram_magic;
static __noinit uint32_t ram_boot_count;

#ifdef SP_APP_BAD
/* The old dummy v2-bad payload carried these markers; keep them in the bad build. */
__attribute__((used)) const char sp_bad_marker[] = "SPMARK- HEALTH=bad";
#endif

int main(void)
{
    const uint8_t slot = (uint8_t)APP_SLOT_ID;
    uint32_t slot_base = (slot == 0u) ? SP_SLOT_A_BASE : SP_SLOT_B_BASE;
    uint32_t version = *(const volatile uint32_t *)(uintptr_t)(slot_base + 0x08u);
    uint32_t image_counter = *(const volatile uint32_t *)(uintptr_t)(slot_base + 0x0Cu);
    const struct sp_boot_flash_ops *ops = health_flash_ops();
    struct sp_boot_state st;
    uint32_t raw_word = ram_magic;

    if (ram_magic == 0x5AFE5AFEu) {
        ram_boot_count++;
    } else {
        ram_magic = 0x5AFE5AFEu;
        ram_boot_count = 1u;
    }
    printk("APP ram_raw=%08x ram_boot=%u\n", (unsigned)raw_word, (unsigned)ram_boot_count);
    if (sp_boot_state_load(ops, &st) != 0) {
        memset(&st, 0, sizeof(st));
        sp_boot_state_factory(&st);
    }
    printk("APP slot=%c version=%u trial=%u attempts=%u\n", slot == 0u ? 'A' : 'B',
           (unsigned)version, (unsigned)st.trial, (unsigned)st.attempts);

#ifdef SP_APP_BAD
    k_sleep(K_MSEC(3000));
    printk("APP BAD_REQ slot=%c version=%u\n", slot == 0u ? 'A' : 'B', (unsigned)version);
    health_request_reset("bad");
#else
    if (st.trial != 0u && st.pending_slot == slot) {
        k_sleep(K_MSEC(2000));
        (void)health_confirm(slot, version, image_counter, &st);
    }
#endif
    while (true) {
        k_sleep(K_SECONDS(1));
    }
    return 0;
}
