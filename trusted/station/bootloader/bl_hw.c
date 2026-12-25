/* SkyPatch boot-probe bootloader hardware helpers. */
#include "bl_hw.h"

#include <stdarg.h>

#define SYST_CSR (*(volatile uint32_t *)0xE000E010u)
#define SYST_RVR (*(volatile uint32_t *)0xE000E014u)
#define SYST_CVR (*(volatile uint32_t *)0xE000E018u)
#define SYST_CTRL_ENABLE 0x1u
#define SYST_CTRL_CLKSOURCE 0x4u
#define SYST_PERIOD 0x1000000u
#define CYCLES_PER_US 168u

#define SCB_VTOR (*(volatile uint32_t *)0xE000ED08u)
#define SCB_ICSR (*(volatile uint32_t *)0xE000ED04u)
#define NVIC_ICER ((volatile uint32_t *)0xE000E180u)
#define NVIC_ICPR ((volatile uint32_t *)0xE000E280u)

#define RCC_AHB1ENR (*(volatile uint32_t *)0x40023830u)
#define RCC_APB1ENR (*(volatile uint32_t *)0x40023840u)
#define GPIOA_MODER (*(volatile uint32_t *)0x40020000u)
#define GPIOA_AFRL (*(volatile uint32_t *)0x40020020u)
#define USART2_SR (*(volatile uint32_t *)0x40004400u)
#define USART2_DR (*(volatile uint32_t *)0x40004404u)
#define USART2_BRR (*(volatile uint32_t *)0x40004408u)
#define USART2_CR1 (*(volatile uint32_t *)0x4000440Cu)

static uint64_t time_cycles;
static uint32_t time_last_cvr;

/* Minimal freestanding memory helpers (bootloader links without libc). */
void *memcpy(void *dst, const void *src, size_t n)
{
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;

    while (n-- > 0u) {
        *d++ = *s++;
    }
    return dst;
}

void *memset(void *dst, int c, size_t n)
{
    uint8_t *d = (uint8_t *)dst;

    while (n-- > 0u) {
        *d++ = (uint8_t)c;
    }
    return dst;
}

int memcmp(const void *a, const void *b, size_t n)
{
    const uint8_t *pa = (const uint8_t *)a;
    const uint8_t *pb = (const uint8_t *)b;

    while (n-- > 0u) {
        if (*pa != *pb) {
            return (int)*pa - (int)*pb;
        }
        pa++;
        pb++;
    }
    return 0;
}

void bl_time_poll(void)
{
    uint32_t cur = SYST_CVR;
    uint32_t last = time_last_cvr;
    uint32_t d;

    if (cur <= last) {
        d = last - cur;
    } else {
        d = (uint32_t)(last + (SYST_PERIOD - cur));
    }
    time_cycles += d;
    time_last_cvr = cur;
}

uint32_t bl_time_us(void)
{
    bl_time_poll();
    return (uint32_t)(time_cycles / CYCLES_PER_US);
}

void bl_hw_init(void)
{
    /* Free-running SysTick down counter: 24-bit, core clock 168 MHz (Renode NVIC frequency),
     * no interrupt (TICKINT=0). SYST_CVR clears on write; the reload value is 0xFFFFFF. */
    SYST_CSR = 0u;
    SYST_RVR = 0x00FFFFFFu;
    SYST_CVR = 0u;
    SYST_CSR = SYST_CTRL_ENABLE | SYST_CTRL_CLKSOURCE;
    time_cycles = 0u;
    time_last_cvr = SYST_CVR;

    /* USART2 on PA2/PA3 AF7, 115200 8N1 (APB1 42 MHz -> BRR 365), polling TX. */
    RCC_AHB1ENR |= (1u << 0);
    RCC_APB1ENR |= (1u << 17);
    GPIOA_MODER = (GPIOA_MODER & ~((3u << 4) | (3u << 6))) | (2u << 4) | (2u << 6);
    GPIOA_AFRL = (GPIOA_AFRL & ~((0xFu << 8) | (0xFu << 12))) | (7u << 8) | (7u << 12);
    USART2_BRR = 365u;
    USART2_CR1 = (1u << 13) | (1u << 3) | (1u << 2);
}

void bl_putc(char c)
{
    uint32_t timeout = 1000000u;

    while ((USART2_SR & (1u << 7)) == 0u && timeout-- > 0u) {
    }
    USART2_DR = (uint32_t)(uint8_t)c;
}

void bl_puts(const char *s)
{
    while (*s != '\0') {
        bl_putc(*s++);
    }
}

static void put_uint(uint32_t v, uint32_t base, int width, char pad)
{
    char buf[12];
    int n = 0;

    if (v == 0u) {
        buf[n++] = '0';
    } else {
        while (v != 0u) {
            uint32_t d = v % base;

            buf[n++] = (char)(d < 10u ? ('0' + d) : ('a' + d - 10u));
            v /= base;
        }
    }
    while (n < width) {
        bl_putc(pad);
        width--;
    }
    while (n > 0) {
        bl_putc(buf[--n]);
    }
}

void bl_printf(const char *fmt, ...)
{
    va_list ap;

    va_start(ap, fmt);
    while (*fmt != '\0') {
        if (*fmt != '%') {
            bl_putc(*fmt++);
            continue;
        }
        fmt++;
        {
            char pad = ' ';
            int width = 0;
            int neg = 0;

            if (*fmt == '0') {
                pad = '0';
                fmt++;
            }
            while (*fmt >= '0' && *fmt <= '9') {
                width = width * 10 + (*fmt - '0');
                fmt++;
            }
            if (*fmt == 'u') {
                put_uint(va_arg(ap, uint32_t), 10u, width, pad);
                fmt++;
            } else if (*fmt == 'd') {
                int32_t v = va_arg(ap, int32_t);

                if (v < 0) {
                    neg = 1;
                    v = -v;
                }
                if (neg) {
                    bl_putc('-');
                }
                put_uint((uint32_t)v, 10u, width, pad);
                fmt++;
            } else if (*fmt == 'x') {
                put_uint(va_arg(ap, uint32_t), 16u, width, pad);
                fmt++;
            } else if (*fmt == 's') {
                bl_puts(va_arg(ap, const char *));
                fmt++;
            } else if (*fmt == 'c') {
                bl_putc((char)va_arg(ap, int));
                fmt++;
            } else if (*fmt == '%') {
                bl_putc('%');
                fmt++;
            } else {
                bl_putc('%');
            }
        }
    }
    va_end(ap);
}

void jump_to(uint32_t vector_table)
{
    uint32_t msp = *(const volatile uint32_t *)vector_table;
    uint32_t reset = *(const volatile uint32_t *)(vector_table + 4u);

    __asm__ volatile ("cpsid i" ::: "memory");
    SYST_CSR = 0u;
    SCB_ICSR = (1u << 25) | (1u << 27) | (1u << 28); /* clear PendST/PendSV/Pend */
    for (int i = 0; i < 8; i++) {
        NVIC_ICER[i] = 0xFFFFFFFFu;
        NVIC_ICPR[i] = 0xFFFFFFFFu;
    }
    SCB_VTOR = vector_table;
    __asm__ volatile ("dsb\n\tisb" ::: "memory");
    __asm__ volatile (
        "msr msp, %0\n\t"
        "dsb\n\t"
        "isb\n\t"
        "bx %1\n\t"
        :
        : "r"(msp), "r"(reset)
        : "memory");
    __builtin_unreachable();
}

void bl_halt(void)
{
    for (;;) {
        __asm__ volatile ("wfi");
    }
}


/* ---- STM32F4 flash controller (journal pages 1 and 2) ---------------------------------- */

#define FLASH_R_BASE 0x40023C00u
#define FLASH_KEYR (*(volatile uint32_t *)(FLASH_R_BASE + 0x04u))
#define FLASH_SR (*(volatile uint32_t *)(FLASH_R_BASE + 0x0Cu))
#define FLASH_CR (*(volatile uint32_t *)(FLASH_R_BASE + 0x10u))
#define FLASH_KEY1 0x45670123u
#define FLASH_KEY2 0xCDEF89ABu
#define FLASH_SR_BSY (1u << 16)
#define FLASH_CR_PG (1u << 0)
#define FLASH_CR_SER (1u << 1)
#define FLASH_CR_SNB_SHIFT 3u
#define FLASH_CR_SNB_MASK (0xFu << FLASH_CR_SNB_SHIFT)
#define FLASH_CR_PSIZE_MASK (3u << 8)
#define FLASH_CR_PSIZE_X32 (2u << 8)
#define FLASH_CR_STRT (1u << 16)
#define FLASH_CR_LOCK (1u << 31)
#define FLASH_PAGE_ADDR(p) (0x08004000u + (uint32_t)(p) * 0x4000u)

static int flash_wait_ready(void)
{
    for (uint32_t i = 0u; i < 2000000u; i++) {
        if ((FLASH_SR & FLASH_SR_BSY) == 0u) {
            return 0;
        }
    }
    return -1;
}

static void flash_unlock(void)
{
    if ((FLASH_CR & FLASH_CR_LOCK) != 0u) {
        FLASH_KEYR = FLASH_KEY1;
        FLASH_KEYR = FLASH_KEY2;
    }
}

int bl_flash_read(uint8_t page, uint32_t off, uint8_t *buf, size_t len)
{
    if (page > 1u || off + len > 0x4000u) {
        return -1;
    }
    for (size_t i = 0u; i < len; i++) {
        buf[i] = ((const volatile uint8_t *)(uintptr_t)(FLASH_PAGE_ADDR(page) + off))[i];
    }
    return 0;
}

int bl_flash_program(uint8_t page, uint32_t off, const uint8_t *data, size_t len)
{
    uint32_t addr = FLASH_PAGE_ADDR(page) + off;

    if (page > 1u || off + len > 0x4000u || (off & 3u) != 0u || (len & 3u) != 0u) {
        return -1;
    }
    flash_unlock();
    if (flash_wait_ready() != 0) {
        return -1;
    }
    FLASH_SR = 0x000000F3u;
    FLASH_CR = (FLASH_CR & ~(FLASH_CR_SER | FLASH_CR_SNB_MASK | FLASH_CR_PSIZE_MASK)) |
               FLASH_CR_PSIZE_X32 | FLASH_CR_PG;
    for (size_t i = 0u; i < len; i += 4u) {
        uint32_t w = (uint32_t)data[i] | ((uint32_t)data[i + 1u] << 8) |
                     ((uint32_t)data[i + 2u] << 16) | ((uint32_t)data[i + 3u] << 24);

        *(volatile uint32_t *)(uintptr_t)(addr + (uint32_t)i) = w;
        if (flash_wait_ready() != 0) {
            FLASH_CR &= ~FLASH_CR_PG;
            return -1;
        }
    }
    FLASH_CR &= ~FLASH_CR_PG;
    FLASH_SR = 0x000000F3u;
    return 0;
}

int bl_flash_erase_page(uint8_t page)
{
    uint32_t sector = (uint32_t)page + 1u;

    if (page > 1u) {
        return -1;
    }
    flash_unlock();
    if (flash_wait_ready() != 0) {
        return -1;
    }
    FLASH_SR = 0x000000F3u;
    FLASH_CR = (FLASH_CR & ~(FLASH_CR_PG | FLASH_CR_SNB_MASK | FLASH_CR_PSIZE_MASK)) |
               FLASH_CR_SER | (sector << FLASH_CR_SNB_SHIFT) | FLASH_CR_PSIZE_X32;
    FLASH_CR |= FLASH_CR_STRT;
    if (flash_wait_ready() != 0) {
        FLASH_CR &= ~FLASH_CR_SER;
        return -1;
    }
    FLASH_CR &= ~FLASH_CR_SER;
    FLASH_SR = 0x000000F3u;
    return 0;
}
