/* Counts boots in flash sector 11 (0x080E0000): each boot programs one more word.
 * Answers: does firmware-written flash survive `machine Reset`, does erase work,
 * how long do write and erase take in virtual time. */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/flash.h>
#include <zephyr/sys/printk.h>
#include <zephyr/linker/section_tags.h>

static __noinit uint32_t ram_canary[2]; /* survives a reset only if RAM is kept */

#define SECTOR_OFF 0xE0000u
#define SECTOR_SIZE 0x20000u
#define ERASE_AT_BOOT 4u /* the 4th counted boot erases the sector afterwards */

static const struct device *const fl = DEVICE_DT_GET(DT_CHOSEN(zephyr_flash_controller));
static const uint32_t marker = 0xC0FFEE42u; /* const in the ELF: is the image reloaded? */

int main(void)
{
    uint32_t words = 0, w;
    uint64_t t0, t1;

    printk("FP start uptime_ms=%u ready=%d marker=%08x\n", k_uptime_get_32(), device_is_ready(fl), marker);
    for (words = 0; words < 64; words++) {
        flash_read(fl, SECTOR_OFF + 4u * words, &w, 4);
        if ((w >> 16) != 0xB007u) {
            break; /* flash outside the ELF starts as 0x00000000 here, not 0xFF */
        }
        printk("FP word %u = %08x\n", words, w);
    }
    printk("FP boots_before=%u\n", words);
    w = 0xB0070000u | (words + 1u);
    t0 = k_cycle_get_64();
    int rc = flash_write(fl, SECTOR_OFF + 4u * words, &w, 4);
    t1 = k_cycle_get_64();
    printk("FP write rc=%d us=%u\n", rc, (unsigned)k_cyc_to_us_floor64(t1 - t0));
    flash_read(fl, SECTOR_OFF + 4u * words, &w, 4);
    printk("FP readback %08x\n", w);
    if (words + 1u == ERASE_AT_BOOT) {
        t0 = k_cycle_get_64();
        rc = flash_erase(fl, SECTOR_OFF, SECTOR_SIZE);
        t1 = k_cycle_get_64();
        flash_read(fl, SECTOR_OFF, &w, 4);
        printk("FP erase rc=%d us=%u first=%08x\n", rc, (unsigned)k_cyc_to_us_floor64(t1 - t0), w);
    }
    /* 0 -> 1 without erase: program 0xFFFFFFFF over the word just written */
    {
        uint32_t ones = 0xFFFFFFFFu, back = 0;
        int r2 = flash_write(fl, SECTOR_OFF + 4u * words, &ones, 4);
        flash_read(fl, SECTOR_OFF + 4u * words, &back, 4);
        printk("FP zero-to-one rc=%d back=%08x (was %08x)\n", r2, back, w);
        flash_write(fl, SECTOR_OFF + 4u * words, &w, 4); /* restore the counter word */
        flash_read(fl, SECTOR_OFF + 4u * words, &back, 4);
        printk("FP restore back=%08x\n", back);
    }
    printk("FP ram canary %08x %08x\n", ram_canary[0], ram_canary[1]);
    if (ram_canary[0] == 0x5AFE5AFEu) {
        ram_canary[1]++;
    } else {
        ram_canary[0] = 0x5AFE5AFEu;
        ram_canary[1] = 1u;
    }
    printk("FP done\n");
    return 0;
}
