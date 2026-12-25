/* The board's half of the comparison in board.py. The graded firmware has booted and run; board.py
 * then moves the program counter to pg_board_replay, which runs every recorded call through
 * rpc_server.c against the functions inside the firmware, with the kernel's memory and the
 * registers as the firmware left them. It touches no peripheral, so each access Renode logs
 * meanwhile is a module's. pg_board_print, started the same way, prints one CRC-32 per answer.
 *
 * No expected value is on this board. */
#include <stdint.h>
#include <string.h>

#define PG_LAST 0xFFFFFFFFu
#define USART2_DR (*(volatile uint32_t *)0x40004404u)
#define USART2_CR1 (*(volatile uint32_t *)0x4000440Cu)

extern const uint32_t pg_calls[];  /* board.ld: board.py loads the recorded calls here ... */
extern uint32_t pg_answers[];      /* ... and the CRCs of the answers are kept here */
static uint32_t crc_table[256];
static volatile uint32_t answered;
static volatile uint32_t finished;

void pg_rpc_run(uint32_t fn, const void *request, size_t len, const uint8_t **answer, size_t *answer_len);

__attribute__((noreturn)) void pg_board_stop(int why)
{
    (void)why;
    for (;;) {
        __asm__ volatile("nop");
    }
}

static uint32_t crc32(const uint8_t *data, size_t n)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < n; i++) {
        crc = crc_table[(crc ^ data[i]) & 0xFFu] ^ (crc >> 8);
    }
    return ~crc;
}

__attribute__((used, noreturn)) static void replay(void)
{
    const uint32_t *at = pg_calls;
    for (uint32_t i = 0; i < 256u; i++) {
        uint32_t c = i;
        for (int bit = 0; bit < 8; bit++) {
            c = (c >> 1) ^ ((c & 1u) != 0u ? 0xEDB88320u : 0u);
        }
        crc_table[i] = c;
    }
    while (at[0] != PG_LAST) {
        const uint8_t *answer;
        size_t len;
        pg_rpc_run(at[0], &at[2], at[1], &answer, &len);
        pg_answers[answered] = crc32(answer, len);
        answered++;
        at += 2u + (at[1] + 3u) / 4u;
    }
    finished = 1u;
    pg_board_stop(0);
}

static void text(const char *s)
{
    while (*s != '\0') {
        USART2_DR = (uint8_t)*s++;
    }
}

__attribute__((used, noreturn)) static void print(void)
{
    USART2_CR1 = (1u << 13) | (1u << 3); /* USART and transmitter on, no interrupts */
    text("\nANSWERS\n");
    for (uint32_t n = 0; n < answered; n++) {
        char line[10];
        for (int i = 0; i < 8; i++) {
            line[i] = "0123456789abcdef"[(pg_answers[n] >> (28 - 4 * i)) & 15u];
        }
        line[8] = '\n';
        line[9] = '\0';
        text(line);
    }
    text(finished != 0u ? "END\n" : "STOP\n");
    pg_board_stop(0);
}

/* Interrupts off first: from here on the kernel stands still. The modules run on the stack of the
 * firmware's own worker thread (PG_MODULE_STACK, board.py). */
__attribute__((naked, noreturn)) void pg_board_replay(void)
{
    __asm__ volatile("cpsid i\n ldr r0, =%c0\n mov sp, r0\n b replay\n .ltorg" : : "i"(PG_MODULE_STACK));
}

__attribute__((naked, noreturn)) void pg_board_print(void)
{
    __asm__ volatile("cpsid i\n ldr r0, =pg_stack_top\n mov sp, r0\n b print\n .ltorg");
}
