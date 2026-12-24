/* SkyPatch boot-probe Zephyr application: linked for slot A or slot B (1 KiB header before it).
 * Prints one APP line per second for 5 s (SysTick/kernel), echoes every USART3 byte + 1 from the
 * RX interrupt (vector table/interrupts), and at 3 s writes a 64-byte pattern into the inactive
 * slot at offset 0x8000 and a word into sector 2 with Zephyr's flash API (reset evidence). */
#include <stdint.h>
#include <stdbool.h>

#include <zephyr/device.h>
#include <zephyr/drivers/flash.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/linker/section_tags.h>

#ifndef APP_SLOT_ID
#define APP_SLOT_ID 0
#endif

#define SLOT_A_BASE 0x08020000u
#define SLOT_B_BASE 0x08040000u
#define SLOT_PAYLOAD_OFFSET 0x400u
#define SLOT_SIZE 0x20000u
#define FLASH_SLOT_A_OFF 0x20000u
#define FLASH_SLOT_B_OFF 0x40000u
#define FLASH_SECTOR2_OFF 0x8000u
#define FLASH_SECTOR2_SIZE 0x4000u
#define PATTERN_OFF_IN_SLOT 0x8000u
#define PATTERN_LEN 64u
#define PATTERN_WORD 0x53503038u /* "SP08" */

static const struct device *const echo_uart = DEVICE_DT_GET(DT_NODELABEL(usart3));
static const struct device *const flash_dev =
    DEVICE_DT_GET(DT_CHOSEN(zephyr_flash_controller));

static __noinit uint32_t ram_magic;
static __noinit uint32_t ram_boot_count;

static void echo_irq_handler(const struct device *dev, void *user_data)
{
    uint8_t c;

    ARG_UNUSED(user_data);
    while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
        if (uart_fifo_read(dev, &c, 1) == 1) {
            uart_poll_out(dev, (uint8_t)(c + 1u));
        }
    }
}

static void write_reset_evidence(void)
{
    uint8_t pattern[PATTERN_LEN];
    uint32_t word = PATTERN_WORD;
    uint32_t inactive_off = (APP_SLOT_ID == 0) ? FLASH_SLOT_B_OFF : FLASH_SLOT_A_OFF;
    int pat_rc;
    int word_rc;

    for (uint32_t i = 0u; i < PATTERN_LEN; i++) {
        pattern[i] = (uint8_t)(0xA0u + i);
    }
    pat_rc = flash_write(flash_dev, inactive_off + PATTERN_OFF_IN_SLOT, pattern, sizeof(pattern));
    (void)flash_erase(flash_dev, FLASH_SECTOR2_OFF, FLASH_SECTOR2_SIZE);
    word_rc = flash_write(flash_dev, FLASH_SECTOR2_OFF, &word, sizeof(word));
    printk("APP flash_written pat_rc=%d word_rc=%d\n", pat_rc, word_rc);
}

int main(void)
{
    uint32_t slot_base = (APP_SLOT_ID == 0) ? SLOT_A_BASE : SLOT_B_BASE;
    char slot_char = (APP_SLOT_ID == 0) ? 'A' : 'B';
    uint32_t version = *(const volatile uint32_t *)(uintptr_t)(slot_base + 0x08u);
    bool written = false;

    if (ram_magic == 0x5AFE5AFEu) {
        ram_boot_count++;
    } else {
        ram_magic = 0x5AFE5AFEu;
        ram_boot_count = 1u;
    }
    printk("APP ram_boot=%u\n", (unsigned)ram_boot_count);

    (void)uart_irq_callback_user_data_set(echo_uart, echo_irq_handler, NULL);
    uart_irq_rx_enable(echo_uart);

    for (int i = 1; i <= 5; i++) {
        uint32_t uptime_ms;

        k_sleep(K_MSEC(1000));
        uptime_ms = k_uptime_get_32();
        if (!written && uptime_ms >= 3000u) {
            write_reset_evidence();
            written = true;
        }
        printk("APP slot=%c version=%u uptime_ms=%u\n", slot_char, (unsigned)version,
               (unsigned)uptime_ms);
    }
    while (true) {
        k_sleep(K_SECONDS(10));
    }
    return 0;
}
