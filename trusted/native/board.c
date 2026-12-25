/* The board's half of the comparison in board.py: a start without a kernel, then every recorded
 * call run by rpc_server.c against the functions inside the graded channel ELF.
 *
 * Prints one CRC-32 per answer on USART2, "END" after the last, "STOP <why>" on a fault or a call
 * that does not fit. No expected value is on this board. */
#include <stdint.h>
#include <string.h>

#define PG_CALLS 0x90100000u  /* board.py loads the recorded calls here */
#define PG_LAST 0xFFFFFFFFu
#define USART2_DR (*(volatile uint32_t *)0x40004404u)
#define USART2_CR1 (*(volatile uint32_t *)0x4000440Cu)

extern uint32_t pg_stack_top[];
void pg_board_start(void);

static void text(const char *s)
{
    while (*s != '\0') {
        USART2_DR = (uint8_t)*s++;
    }
}

static __attribute__((noreturn)) void halt(void)
{
    for (;;) {
        __asm__ volatile("cpsid i\n wfi");
    }
}

__attribute__((noreturn)) void pg_board_stop(int why)
{
    text(why == 4 ? "STOP call\n" : "STOP fault\n");
    halt();
}

static void fault(void)
{
    pg_board_stop(1);
}

__attribute__((section(".vectors"), used)) static void *const vectors[16] = {
    pg_stack_top, pg_board_start, fault, fault, fault, fault, fault, fault,
    fault, fault, fault, fault, fault, fault, fault, fault,
};

void pg_rpc_run(uint32_t fn, const void *request, size_t len, const uint8_t **answer, size_t *answer_len);

static uint32_t crc_table[256];

static void number(const uint8_t *data, size_t n)
{
    char line[10];
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < n; i++) {
        crc = crc_table[(crc ^ data[i]) & 0xFFu] ^ (crc >> 8);
    }
    crc = ~crc;
    for (int i = 0; i < 8; i++) {
        line[i] = "0123456789abcdef"[(crc >> (28 - 4 * i)) & 15u];
    }
    line[8] = '\n';
    line[9] = '\0';
    text(line);
}

void pg_board_start(void)
{
    const uint32_t *at = (const uint32_t *)PG_CALLS;
    USART2_CR1 = (1u << 13) | (1u << 3); /* USART and transmitter on */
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
        number(answer, len);
        at += 2u + (at[1] + 3u) / 4u;
    }
    text("END\n");
    halt();
}
