/* SkyPatch boot-probe bootloader: choose the slot from the active-slot word, verify it,
 * verify the other slot on failure (secure boot) and jump to the Zephyr slot application. */
#include <stdint.h>

#include "bl_hw.h"
#include "bl_verify.h"
#include "sp_image.h"

#define ACTIVE_SLOT_ADDR 0x08004000u
#define ACTIVE_SLOT_A 0xFFFFFFFEu
#define ACTIVE_SLOT_B 0xFFFFFFFCu

static const char *slot_name(uint8_t slot)
{
    return slot == BL_SLOT_A ? "A" : "B";
}

int main(void)
{
    uint32_t active_word;
    uint8_t active;
    uint8_t order[2];

    bl_hw_init();
    active_word = *(const volatile uint32_t *)ACTIVE_SLOT_ADDR;
    active = (active_word == ACTIVE_SLOT_B) ? BL_SLOT_B : BL_SLOT_A;
    order[0] = active;
    order[1] = (uint8_t)(active ^ 1u);

    for (int i = 0; i < 2; i++) {
        uint8_t slot = order[i];
        uint32_t base = sp_slot_base(slot);
        struct bl_verify_result res;
        uint32_t t_log;

        bl_time_us();
        (void)bl_verify_mem((const uint8_t *)(uintptr_t)base, SP_SLOT_SIZE, slot, &res);
        t_log = bl_time_us();
        bl_printf("BL t_us=%u verify slot=%s rc=%d sha_us=%u sig_us=%u\n", t_log,
                  slot_name(slot), res.rc, res.sha_us, res.sig_us);
        if (res.rc == BL_RESULT_OK) {
            bl_printf("BL jump slot=%s\n", slot_name(slot));
            jump_to(res.load_address);
        }
    }
    bl_puts("BOOT_HALT\n");
    bl_halt();
}
