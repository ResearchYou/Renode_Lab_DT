/*
 * SkyPatch bootloader spike: pick slot A or B from the slot selector and jump.
 *
 * The selector is one 32-bit word at 0x08004000 (sector 1 is the journal in the
 * scenario; only the word matters here): 0 = slot A, 1 = slot B, 0xFFFFFFFF
 * (erased) = slot A. Before jumping the bootloader leaves a marker word at
 * 0x2001FFF0: bits 16-31 are MARKER_RUNNING, bits 13-15 the slot base fracted and
 * bits 0-15 the reason code. The app ORs `'A'`/`'B'` into it and never clears it,
 * so the Renode log shows the whole chain that ran (a bare-metal bootloader has no
 * UART log of its own). `cpu PC` after every step shows the bootloader's entry.
 */

#include <stdint.h>

#define SELECTOR_ADDR 0x08004000u
#define SELECT_A 0u
#define SELECT_B 1u
#define SELECT_ERASED 0xFFFFFFFFu

#define SLOT_A_BASE 0x08020000u
#define SLOT_B_BASE 0x08040000u
#define IMAGE_ENTRY_OFFSET 0x100u

#define IMAGE_MAGIC_OFFSET 0x00u     /* the image header starts at the slot base */
#define IMAGE_HEADER_OFFSET 0x04u    /* vector table offset and vector count, one word */
#define IMAGE_MAGIC 0x53504B31u      /* "SPK1" */
#define HEADER_ENTRY_OFFSET 0xFFu    /* an entry offset above the header's 0x100 */
#define HEADER_VECTORS_MASK 0x07FFu  /* the low 11 bits count image vectors */

#define IMAGE_VECTORS 32u            /* the app's own vector table: 0x80 bytes */
#define FILLER 0x00u

#define RAM_MARKER_ADDR 0x2001FFF0u
#define MARKER_RUNNING 0x600D0000u
#define MARKER_SLOT_SHIFT 13u
#define MARKER_NO_IMAGE 0xBAD00000u
#define MARKER_BAD_SLOT 0xBAD10000u
#define MARKER_BAD_MAGIC 0xBAD20000u
#define MARKER_BAD_HEADER 0xBAD30000u
#define MARKER_BAD_SIZE 0xBAD40000u
#define MARKER_FILLED 0xBAD50000u
#define MARKER_BAD_BASE 0xBAD60000u

#define SRAM_END 0x20020000u
#define MIN_STACK 0x400u /* words below the marker and the stack */
#define NVIC_ISER0 0xE000E100u
#define NVIC_ICER0 0xE000E180u
#define NVIC_ICPR0 0xE000E280u
#define NVIC_REGS 32u
#define SCB_ICSR 0xE000ED04u
#define SCB_ICSR_PENDSVCLR (1u << 27)
#define SCB_ICSR_PENDSTCLR (1u << 25)
#define SCB_VTOR 0xE000ED08u
#define SCB_SHCSR 0xE000ED24u
#define SCB_SHCSR_FAULT_WORD 0x000F0000u

typedef void (*reset_handler_t)(void);

static const uint32_t *word_at(uint32_t address)
{
    return (const uint32_t *)address;
}

/* Reason codes only; the run that set them ends in `cpu PC`, the next one is in the log. */
static void set_marker(uint32_t base, uint32_t code)
{
    *(volatile uint32_t *)RAM_MARKER_ADDR = MARKER_RUNNING | ((base >> 15) << MARKER_SLOT_SHIFT) | code;
}

static uint32_t check_slot(uint32_t base)
{
    const volatile uint32_t *header = word_at(base);
    uint32_t payload_header = header[IMAGE_HEADER_OFFSET / 4u];
    uint32_t entry = payload_header & HEADER_ENTRY_OFFSET;
    uint32_t vectors = payload_header & HEADER_VECTORS_MASK;

    if (header[IMAGE_MAGIC_OFFSET / 4u] != IMAGE_MAGIC) {
        return MARKER_BAD_MAGIC;
    }
    if (entry <= HEADER_ENTRY_OFFSET) {
        return MARKER_BAD_HEADER;
    }
    if (vectors == 0 || vectors > IMAGE_VECTORS) {
        return MARKER_BAD_HEADER;
    }
    /* the vector table size rounded up to a power of two, as SCB->VTOR wants it */
    if ((base + entry) & (vectors * 4u - 1u)) {
        return MARKER_BAD_BASE;
    }
    if (*(const volatile uint32_t *)(base + entry) != FILLER) {
        return MARKER_FILLED;
    }
    return 0;
}

static void jump_to(uint32_t base)
{
    const uint32_t *vectors = word_at(base);
    uint32_t entry = vectors[IMAGE_HEADER_OFFSET / 4u] & HEADER_ENTRY_OFFSET;
    const uint32_t *image = word_at(base + entry);

    for (uint32_t reg = 0; reg < NVIC_REGS; reg++) {
        *(volatile uint32_t *)(NVIC_ICER0 + 4u * reg) = 0xFFFFFFFFu;
        *(volatile uint32_t *)(NVIC_ICPR0 + 4u * reg) = 0xFFFFFFFFu;
    }
    *(volatile uint32_t *)SCB_ICSR = SCB_ICSR_PENDSVCLR | SCB_ICSR_PENDSTCLR;
    *(volatile uint32_t *)SCB_SHCSR |= SCB_SHCSR_FAULT_WORD;
    *(volatile uint32_t *)SCB_VTOR = base + entry;

    __asm__ volatile("msr msp, %0\n\t"
                     "cpsie i\n\t"
                     "bx %1\n\t"
                     :
                     : "r"(image[0]), "r"(image[1])
                     : "memory");
    __builtin_unreachable();
}

static uint32_t selector(void)
{
    return *(volatile uint32_t *)SELECTOR_ADDR;
}

int main(void)
{
    uint32_t base;

    switch (selector()) {
    case SELECT_B:
        base = SLOT_B_BASE;
        break;
    case SELECT_A:
    case SELECT_ERASED:
        base = SLOT_A_BASE;
        break;
    default:
        set_marker(0, MARKER_BAD_SLOT);
        return MARKER_BAD_SLOT;
    }

    uint32_t reason = check_slot(base);

    set_marker(base, reason);
    if (reason != 0) {
        return (int)reason;
    }
    jump_to(base);
    return 0;
}

/* Flash at 0x08000000: initial stack pointer, reset vector, no IRQ entry. */
__attribute__((section(".vectors"), used)) static const reset_handler_t vectors[] = {
    (reset_handler_t)SRAM_END,
    (reset_handler_t)main,
};