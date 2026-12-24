/* SkyPatch boot-probe bootloader startup: vector table and Reset_Handler (Cortex-M4). */
#include <stdint.h>

extern uint32_t _sidata, _sdata, _edata, _sbss, _ebss;
extern int main(void);

void Default_Handler(void)
{
    for (;;) {
    }
}

void Reset_Handler(void)
{
    uint32_t *src = &_sidata;
    uint32_t *dst = &_sdata;

    /* A machine Reset after the Zephyr app can leave a SysTick or peripheral interrupt
     * pending; mask interrupts first, then clear pending state before using the vector table. */
    __asm__ volatile ("cpsid i" ::: "memory");
    /* The bootloader is always linked at the start of flash (sector 0). */
    *(volatile uint32_t *)0xE000ED08u = 0x08000000u;
    *(volatile uint32_t *)0xE000ED04u = (1u << 25) | (1u << 27) | (1u << 28);
    for (int i = 0; i < 8; i++) {
        ((volatile uint32_t *)0xE000E180u)[i] = 0xFFFFFFFFu;
        ((volatile uint32_t *)0xE000E280u)[i] = 0xFFFFFFFFu;
    }
    while (dst < &_edata) {
        *dst++ = *src++;
    }
    dst = &_sbss;
    while (dst < &_ebss) {
        *dst++ = 0u;
    }
    (void)main();
    for (;;) {
    }
}

__attribute__((section(".isr_vector"), used))
const uint32_t g_boot_vectors[16] = {
    0x20020000u, (uint32_t)Reset_Handler, (uint32_t)Default_Handler,
    (uint32_t)Default_Handler, (uint32_t)Default_Handler, (uint32_t)Default_Handler,
    (uint32_t)Default_Handler, (uint32_t)Default_Handler, (uint32_t)Default_Handler,
    (uint32_t)Default_Handler, (uint32_t)Default_Handler, (uint32_t)Default_Handler,
    (uint32_t)Default_Handler, (uint32_t)Default_Handler, (uint32_t)Default_Handler,
    (uint32_t)Default_Handler,
};
