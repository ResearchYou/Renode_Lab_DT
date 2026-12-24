/* SkyPatch boot-probe bootloader hardware helpers (USART2 polling output, SysTick time, jump). */
#ifndef BL_HW_H
#define BL_HW_H

#include <stddef.h>
#include <stdint.h>

/* Init SysTick as a free-running 24-bit down counter (168 MHz, no interrupt) and USART2. */
void bl_hw_init(void);

/* Microseconds since bl_hw_init(); reads the SysTick counter and accumulates wraps. */
uint32_t bl_time_us(void);

void bl_putc(char c);
void bl_puts(const char *s);
void bl_printf(const char *fmt, ...);

/* Disable interrupts, set VTOR, load MSP from word 0 and branch to word 1 of vector_table. */
void jump_to(uint32_t vector_table) __attribute__((noreturn));

/* Stay in the bootloader with the CPU idle (logs BOOT_HALT before calling). */
void bl_halt(void) __attribute__((noreturn));

/* STM32F4 internal flash access for the journal pages (page 0 = sector 1, page 1 = sector 2). */
int bl_flash_read(uint8_t page, uint32_t off, uint8_t *buf, size_t len);
int bl_flash_program(uint8_t page, uint32_t off, const uint8_t *data, size_t len);
int bl_flash_erase_page(uint8_t page);

#endif
