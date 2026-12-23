/*
 * Level 3: the counter and the replay ring must survive a power cut.
 *
 * The host holds after request 6 (AUTH_103), the machine is reset (RAM is
 * cleared) and the host resumes at request 7. Flash sector 1 (0x08004000,
 * 16 KiB) is yours to keep the counter and the nonce ring in; the image ends
 * below it. The flash driver, the record format and its helpers are given
 * below; persist_state and restore_state are left as TODO functions.
 */
#include <stddef.h>
#include <stdint.h>
#include "stm32f4.h"
#include "token_protocol.h"

/* C library routines the compiler may call. The build is -nostdlib, so GCC's
 * implicit calls for struct assignment, zeroing and similar have nowhere else
 * to go. `no-tree-loop-distribute-patterns` stops GCC from turning each loop
 * into a call to itself. */
__attribute__((used, optimize("no-tree-loop-distribute-patterns")))
void *memcpy(void *dst, const void *src, size_t n)
{
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    for (size_t i = 0; i < n; i++) {
        d[i] = s[i];
    }
    return dst;
}

__attribute__((used, optimize("no-tree-loop-distribute-patterns")))
void *memset(void *dst, int c, size_t n)
{
    uint8_t *d = (uint8_t *)dst;
    for (size_t i = 0; i < n; i++) {
        d[i] = (uint8_t)c;
    }
    return dst;
}

static const uint8_t resident_secret[TOKEN_MAC_SIZE] = {
    0x8d, 0x34, 0x77, 0x10, 0x5a, 0xc9, 0x11, 0x42,
    0xa1, 0xe0, 0x63, 0x2f, 0x9b, 0xd2, 0x7c, 0x08,
    0x44, 0x91, 0xb6, 0x35, 0xef, 0x20, 0x19, 0xaa,
    0x6c, 0xde, 0x03, 0x57, 0x88, 0x14, 0xf1, 0x2b,
};

typedef struct {
    uint32_t nonce;
    uint8_t challenge[TOKEN_CHALLENGE_SIZE];
} auth_pair_t;

static auth_pair_t replay_ring[TOKEN_REPLAY_WINDOW];
static uint32_t replay_count;
static uint32_t replay_next;
static uint32_t auth_counter;

static void uart_init(void)
{
    RCC_AHB1ENR |= RCC_AHB1ENR_GPIOAEN;
    RCC_APB2ENR |= RCC_APB2ENR_USART1EN;

    /* PA9 = USART1_TX, AF7. Renode also observes USART writes directly. */
    GPIOA_MODER = (GPIOA_MODER & ~(3U << 18)) | (2U << 18);
    GPIOA_AFRH = (GPIOA_AFRH & ~(0xFU << 4)) | (7U << 4);

    USART1_BRR = 139U;
    USART1_CR1 = USART_CR1_UE | USART_CR1_TE;
}

static void uart_putc(char c)
{
    volatile uint32_t timeout = 200000U;
    while (!(USART1_SR & USART_SR_TXE) && --timeout) {
    }
    USART1_DR = (uint32_t)(uint8_t)c;
}

static void uart_puts(const char *s)
{
    while (*s) {
        uart_putc(*s++);
    }
}

static void uart_uint(uint32_t value)
{
    char buf[11];
    uint32_t index = 0;
    if (value == 0U) {
        uart_putc('0');
        return;
    }
    while (value != 0U && index < sizeof(buf)) {
        buf[index++] = (char)('0' + (value % 10U));
        value /= 10U;
    }
    while (index != 0U) {
        uart_putc(buf[--index]);
    }
}

static void uart_hex32(uint32_t value)
{
    static const char hex[] = "0123456789ABCDEF";
    uart_puts("0x");
    for (int shift = 28; shift >= 0; shift -= 4) {
        uart_putc(hex[(value >> (uint32_t)shift) & 0xFU]);
    }
}

static void copy_from_words(uint8_t *dst)
{
    for (uint32_t i = 0; i < TOKEN_REPORT_SIZE / 4U; i++) {
        uint32_t word = MOCK_OUT_WORD(i);
        dst[(i * 4U) + 0U] = (uint8_t)(word);
        dst[(i * 4U) + 1U] = (uint8_t)(word >> 8);
        dst[(i * 4U) + 2U] = (uint8_t)(word >> 16);
        dst[(i * 4U) + 3U] = (uint8_t)(word >> 24);
    }
}

static void copy_to_words(const uint8_t *src)
{
    for (uint32_t i = 0; i < TOKEN_REPORT_SIZE / 4U; i++) {
        uint32_t word = ((uint32_t)src[(i * 4U) + 0U]) |
                        ((uint32_t)src[(i * 4U) + 1U] << 8) |
                        ((uint32_t)src[(i * 4U) + 2U] << 16) |
                        ((uint32_t)src[(i * 4U) + 3U] << 24);
        MOCK_IN_WORD(i) = word;
    }
}

static int same_challenge(const uint8_t *a, const uint8_t *b)
{
    uint8_t diff = 0U;
    for (uint32_t i = 0; i < TOKEN_CHALLENGE_SIZE; i++) {
        diff |= (uint8_t)(a[i] ^ b[i]);
    }
    return diff == 0U;
}

static int auth_is_replay(const token_request_t *req)
{
    uint32_t lowest_nonce = 0xFFFFFFFFU;
    uint32_t present = replay_count < TOKEN_REPLAY_WINDOW ? replay_count
                                                          : TOKEN_REPLAY_WINDOW;

    for (uint32_t i = 0; i < present; i++) {
        if (replay_ring[i].nonce == req->nonce &&
            same_challenge(replay_ring[i].challenge, req->challenge)) {
            return 1;
        }
        if (replay_ring[i].nonce < lowest_nonce) {
            lowest_nonce = replay_ring[i].nonce;
        }
    }

    /* Full ring and older than anything remembered: the honest host counts up. */
    return replay_count >= TOKEN_REPLAY_WINDOW && req->nonce < lowest_nonce;
}

static void auth_remember(const token_request_t *req)
{
    replay_ring[replay_next].nonce = req->nonce;
    for (uint32_t i = 0; i < TOKEN_CHALLENGE_SIZE; i++) {
        replay_ring[replay_next].challenge[i] = req->challenge[i];
    }
    replay_next = (replay_next + 1U) % TOKEN_REPLAY_WINDOW;
    if (replay_count < TOKEN_REPLAY_WINDOW) {
        replay_count++;
    }
}

static uint32_t rotate_left(uint32_t value, uint32_t bits)
{
    return (value << bits) | (value >> (32U - bits));
}

/* Flash driver, implemented for you. It follows RM0090 section 3.9; you do
 * not need the manual to finish level 3. Call it from persist_state and
 * restore_state below. */

/* Writes the two unlock keys to FLASH_KEYR (KEY1 then KEY2); LOCK clears in
 * FLASH_CR once both are accepted. */
static int flash_unlock(void)
{
    if (!(FLASH_CR & FLASH_CR_LOCK)) {
        return 0;
    }
    FLASH_KEYR = FLASH_KEY1;
    FLASH_KEYR = FLASH_KEY2;
    return (FLASH_CR & FLASH_CR_LOCK) ? -1 : 0;
}

/* Sets LOCK in FLASH_CR so stray writes cannot reach the flash controller. */
static void flash_lock(void)
{
    FLASH_CR |= FLASH_CR_LOCK;
}

/* Polls FLASH_SR BSY until the controller is idle; fails on a timeout or on
 * any error flag in FLASH_SR. */
static int flash_wait_idle(void)
{
    uint32_t spins = 0;
    while (FLASH_SR & FLASH_SR_BSY) {
        if (++spins > 500000U) {
            return -1;
        }
    }
    return (FLASH_SR & FLASH_SR_ERRORS) ? -1 : 0;
}

/* Erases sector 1 (0x08004000, 16 KiB): unlock, FLASH_CR with SER, SNB=1 and
 * PSIZE x32, then STRT, wait for BSY to clear, and lock again. Every word of
 * the sector reads 0xFFFFFFFF afterwards. Erase before you program: a word
 * that was never erased reads 0x00000000 in Renode and programming it
 * "succeeds" without giving you a clean slot. `millis` may be NULL. */
static int flash_erase_sector1(uint32_t *millis)
{
    (void)millis;
    if (flash_unlock() != 0) {
        return -1;
    }
    FLASH_CR = FLASH_CR_SER | (1U << FLASH_CR_SNB_SHIFT) | FLASH_CR_PSIZE_X32;
    FLASH_CR |= FLASH_CR_STRT;
    int rc = flash_wait_idle();
    flash_lock();
    return rc;
}

/* Programs one 32-bit word at `addr`: FLASH_CR with PG and PSIZE x32, write
 * the word to `addr`, wait for BSY to clear, then clear PG. Returns 0 on
 * success, -1 on a wait timeout or an error flag in FLASH_SR. The caller must
 * hold the flash unlocked (flash_unlock) around a run of calls, and erase the
 * sector first. */
static int flash_program_word(uint32_t addr, uint32_t word)
{
    FLASH_CR = FLASH_CR_PG | FLASH_CR_PSIZE_X32;
    *(volatile uint32_t *)addr = word;
    int rc = flash_wait_idle();
    FLASH_CR &= ~FLASH_CR_PG;
    return rc;
}

/* Record format, implemented for you. A record is one snapshot of the state:
 * the magic, the counter, replay_count, replay_next, the 8 ring pairs (a nonce
 * word and the 32 challenge bytes each) and a CRC-8 check word over the rest.
 * RECORD_WORDS is its size in 32-bit words and RECORD_SLOTS is how many
 * records fit in sector 1. A slot holds a record when record_valid() is true;
 * a slot that was never written reads 0xFFFFFFFF in its magic word. */

#define RECORD_MAGIC        0x334B5955UL   /* "UYK3" */
#define RECORD_PAIR_WORDS   9U             /* nonce, challenge and one zero word for the CRC */
#define RECORD_WORDS        (4U + (TOKEN_REPLAY_WINDOW * RECORD_PAIR_WORDS) + 1U)
#define RECORD_SLOTS        (FLASH_SECTOR_1_SIZE / (RECORD_WORDS * 4U))

struct token_record {
    uint32_t magic;
    uint32_t counter;
    uint32_t replay_count;
    uint32_t replay_next;
    uint32_t word[TOKEN_REPLAY_WINDOW * RECORD_PAIR_WORDS];
    uint32_t check;
};

static uint32_t record_addr(uint32_t slot)
{
    return FLASH_SECTOR_1_ADDR + (slot * RECORD_WORDS * 4U);
}

static int record_is_blank(uint32_t slot)
{
    return *(volatile uint32_t *)record_addr(slot) == 0xFFFFFFFFUL;
}

static int record_valid(uint32_t slot)
{
    const struct token_record *rec = (const struct token_record *)record_addr(slot);
    return rec->magic == RECORD_MAGIC &&
           rec->check == token_crc8((const uint8_t *)rec, RECORD_WORDS * 4U - 4U);
}

static void record_read(uint32_t slot, struct token_record *rec)
{
    const volatile uint32_t *src = (const volatile uint32_t *)record_addr(slot);
    uint32_t *dst = (uint32_t *)rec;
    for (uint32_t i = 0; i < RECORD_WORDS; i++) {
        dst[i] = src[i];
    }
}

static void record_from_state(struct token_record *rec)
{
    uint8_t *bytes = (uint8_t *)rec;
    for (uint32_t i = 0; i < RECORD_WORDS * 4U; i++) {
        bytes[i] = 0U;
    }
    rec->magic = RECORD_MAGIC;
    rec->counter = auth_counter;
    rec->replay_count = replay_count;
    rec->replay_next = replay_next;
    for (uint32_t i = 0; i < TOKEN_REPLAY_WINDOW; i++) {
        uint8_t *pair = (uint8_t *)&rec->word[i * RECORD_PAIR_WORDS];
        uint32_t nonce = replay_ring[i].nonce;
        for (uint32_t b = 0; b < 4U; b++) {
            pair[b] = (uint8_t)(nonce >> (8U * b));
        }
        for (uint32_t b = 0; b < TOKEN_CHALLENGE_SIZE; b++) {
            pair[4U + b] = replay_ring[i].challenge[b];
        }
    }
    rec->check = token_crc8(bytes, RECORD_WORDS * 4U - 4U);
}

static void record_to_state(const struct token_record *rec)
{
    auth_counter = rec->counter;
    replay_count = rec->replay_count < TOKEN_REPLAY_WINDOW ? rec->replay_count
                                                           : TOKEN_REPLAY_WINDOW;
    replay_next = rec->replay_next < TOKEN_REPLAY_WINDOW ? rec->replay_next : 0U;
    for (uint32_t i = 0; i < TOKEN_REPLAY_WINDOW; i++) {
        const uint8_t *pair = (const uint8_t *)&rec->word[i * RECORD_PAIR_WORDS];
        replay_ring[i].nonce = (uint32_t)pair[0] | ((uint32_t)pair[1] << 8) |
                               ((uint32_t)pair[2] << 16) | ((uint32_t)pair[3] << 24);
        for (uint32_t b = 0; b < TOKEN_CHALLENGE_SIZE; b++) {
            replay_ring[i].challenge[b] = pair[4U + b];
        }
    }
}

/* Unlocks the flash, programs every word of the record into the slot, locks
 * again and checks the read-back. Returns 0 on success, -1 on a flash error. */
static int record_write(uint32_t slot, const struct token_record *rec)
{
    const uint32_t *words = (const uint32_t *)rec;
    uint32_t addr = record_addr(slot);

    if (flash_unlock() != 0) {
        return -1;
    }
    for (uint32_t i = 0; i < RECORD_WORDS; i++) {
        if (flash_program_word(addr + (i * 4U), words[i]) != 0) {
            flash_lock();
            return -1;
        }
    }
    flash_lock();

    for (uint32_t i = 0; i < RECORD_WORDS; i++) {
        if (*(volatile uint32_t *)(addr + (i * 4U)) != words[i]) {
            return -1;
        }
    }
    return 0;
}

/* Save the current counter and replay ring to flash so they survive a reset.
 * Called after every accepted AUTH.
 *
 * TODO: implement persist_state here.
 *
 * Build the record with record_from_state(), find the first blank slot with
 * record_is_blank() and write the record there with record_write(). If no
 * slot is blank, erase sector 1 with flash_erase_sector1() and write the
 * record to slot 0 (sector 1 is the only one, so between that erase and the
 * write the state is only in RAM; the lab never cuts power there). Print a
 * message with uart_puts() when a write fails. */
static void persist_state(void)
{
    struct token_record rec;

    record_from_state(&rec);
    for (uint32_t slot = 0; slot < RECORD_SLOTS; slot++) {
        if (record_is_blank(slot)) {
            if (record_write(slot, &rec) != 0) {
                uart_puts("TOKEN: FLASH WRITE FAILED\r\n");
            }
            return;
        }
    }
    flash_erase_sector1(0);
    if (record_write(0, &rec) != 0) {
        uart_puts("TOKEN: FLASH WRITE FAILED\r\n");
    }
}

/* At boot, read the newest valid record back from flash into auth_counter and
 * replay_ring / replay_count / replay_next. Called once from main before the
 * request loop; request 7 after the power cut depends on it.
 *
 * TODO: implement restore_state here.
 *
 * Find the newest valid record: the slot with record_valid() true and the
 * highest counter. Load it with record_to_state(). Then compact: erase sector
 * 1 with flash_erase_sector1() and write the same record back to slot 0 with
 * record_write(). If no slot is valid (first boot, or sector 1 holds nothing
 * of yours yet), just erase sector 1. Never erase before you have loaded the
 * newest record. Print the restored counter with uart_uint() so the log
 * shows what came back. */
static void restore_state(void)
{
    struct token_record rec;
    struct token_record newest;
    int found = 0;

    for (uint32_t slot = 0; slot < RECORD_SLOTS; slot++) {
        if (record_valid(slot)) {
            record_read(slot, &rec);
            if (!found || rec.counter >= newest.counter) {
                for (uint32_t w = 0; w < RECORD_WORDS; w++) {
                    ((uint32_t *)&newest)[w] = ((const uint32_t *)&rec)[w];
                }
                found = 1;
            }
        }
    }
    if (found) {
        record_to_state(&newest);
        uart_puts("TOKEN: restored counter=");
        uart_uint(auth_counter);
        uart_puts(" pairs=");
        uart_uint(replay_count);
        uart_puts("\r\n");
    }
    flash_erase_sector1(0);
    if (found && record_write(0, &newest) != 0) {
        uart_puts("TOKEN: FLASH WRITE FAILED\r\n");
    }
}

static void make_lab_mac(const token_request_t *req, uint32_t counter,
                         uint8_t *mac)
{
    uint32_t state[8] = {
        0x243F6A88U, 0x85A308D3U, 0x13198A2EU, 0x03707344U,
        0xA4093822U, 0x299F31D0U, 0x082EFA98U, 0xEC4E6C89U,
    };

    for (uint32_t i = 0; i < 8U; i++) {
        uint32_t secret_word = ((uint32_t)resident_secret[(i * 4U) + 0U]) |
                               ((uint32_t)resident_secret[(i * 4U) + 1U] << 8) |
                               ((uint32_t)resident_secret[(i * 4U) + 2U] << 16) |
                               ((uint32_t)resident_secret[(i * 4U) + 3U] << 24);
        state[i] ^= secret_word ^ req->nonce ^ counter;
    }

    for (uint32_t round = 0; round < 4U; round++) {
        for (uint32_t i = 0; i < TOKEN_CHALLENGE_SIZE; i++) {
            uint32_t lane = i & 7U;
            state[lane] += req->challenge[i] + resident_secret[(i + round) & 31U];
            state[lane] = rotate_left(state[lane], ((i + round) & 7U) + 3U);
            state[lane] ^= state[(lane + 1U) & 7U] + 0x9E3779B9U + round;
        }
    }

    for (uint32_t i = 0; i < 8U; i++) {
        mac[(i * 4U) + 0U] = (uint8_t)(state[i]);
        mac[(i * 4U) + 1U] = (uint8_t)(state[i] >> 8);
        mac[(i * 4U) + 2U] = (uint8_t)(state[i] >> 16);
        mac[(i * 4U) + 3U] = (uint8_t)(state[i] >> 24);
    }
}

static void handle_get_info(const token_request_t *req, token_response_t *rsp)
{
    token_response_init(rsp, req->seq, TOKEN_STATUS_OK, auth_counter);
    rsp->mac[0] = 'Y';
    rsp->mac[1] = 'K';
    rsp->mac[2] = 'M';
    rsp->mac[3] = 'O';
    rsp->mac[4] = 'C';
    rsp->mac[5] = 'K';
    rsp->mac[6] = '1';
    rsp->mac[8] = TOKEN_CMD_GET_INFO;
    rsp->mac[9] = TOKEN_CMD_AUTH;
    token_response_finalize(rsp);

    uart_puts("TOKEN: GET_INFO seq=");
    uart_uint(req->seq);
    uart_puts(" status=OK\r\n");
}

static void handle_auth(const token_request_t *req, token_response_t *rsp,
                        uint32_t status)
{
    int touch = (status & MOCK_STATUS_TOUCH_PRESENT) != 0U;
    uint8_t rsp_status = TOKEN_STATUS_OK;

    if (!touch) {
        rsp_status = TOKEN_STATUS_ERR_TOUCH;
    } else if (auth_is_replay(req)) {
        rsp_status = TOKEN_STATUS_ERR_REPLAY;
    }

    if (rsp_status == TOKEN_STATUS_OK) {
        auth_counter++;
        token_response_init(rsp, req->seq, TOKEN_STATUS_OK, auth_counter);
        make_lab_mac(req, auth_counter, rsp->mac);
        auth_remember(req);
        persist_state();
    } else {
        token_response_init(rsp, req->seq, rsp_status, auth_counter);
    }
    token_response_finalize(rsp);

    uart_puts("TOKEN: AUTH seq=");
    uart_uint(req->seq);
    uart_puts(" touch=");
    uart_uint((uint32_t)touch);
    uart_puts(" nonce=");
    uart_hex32(req->nonce);
    uart_puts(" status=");
    if (rsp_status == TOKEN_STATUS_OK) {
        uart_puts("OK counter=");
        uart_uint(auth_counter);
    } else if (rsp_status == TOKEN_STATUS_ERR_REPLAY) {
        uart_puts("ERR_REPLAY");
    } else {
        uart_puts("ERR_TOUCH");
    }
    uart_puts("\r\n");
}

static void process_report(void)
{
    uint8_t request_bytes[TOKEN_REPORT_SIZE];
    token_response_t rsp;
    token_request_t *req = (token_request_t *)request_bytes;
    uint32_t status = MOCK_STATUS;

    copy_from_words(request_bytes);
    MOCK_CONTROL = MOCK_CONTROL_ACK_OUT;

    if (!token_validate_request(req)) {
        token_response_init(&rsp, req->seq, TOKEN_STATUS_ERR_CRC, auth_counter);
        token_response_finalize(&rsp);
        uart_puts("TOKEN: BAD_CRC\r\n");
    } else if (req->cmd == TOKEN_CMD_GET_INFO) {
        handle_get_info(req, &rsp);
    } else if (req->cmd == TOKEN_CMD_AUTH) {
        handle_auth(req, &rsp, status);
    } else {
        token_response_init(&rsp, req->seq, TOKEN_STATUS_ERR_CMD, auth_counter);
        token_response_finalize(&rsp);
        uart_puts("TOKEN: UNKNOWN_CMD\r\n");
    }

    copy_to_words((const uint8_t *)&rsp);
    MOCK_CONTROL = MOCK_CONTROL_SEND_IN;
}

int main(void)
{
    uart_init();
    uart_puts("TOKEN: boot YK-MOCK challenge-response\r\n");
    uart_puts("TOKEN: resident secret loaded, touch-required auth enabled\r\n");

    restore_state();

    while (1) {
        uint32_t status = MOCK_STATUS;
        if (status & MOCK_STATUS_OUT_READY) {
            process_report();
        }
        if (status & MOCK_STATUS_DONE) {
            uart_puts("TOKEN: SCRIPT COMPLETE\r\n");
            break;
        }
    }

    while (1) {
    }
}