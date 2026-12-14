/*
 * Level 3 spike: the counter and the replay ring live in flash sector 1
 * (0x08004000), append-only RING records:
 * [0..3] magic, [4..7] counter, [8..11] nonce, [12..31] challenge, [32..43]
 * zero, [44] CRC8 over [0..43]. A nonce of 0 marks a boot record, which only
 * carries the counter. The counter is the highest record counter and the ring
 * is the newest 8 nonce records, so a reset reads the newest state back. A
 * record whose magic is not RING or whose CRC8 is bad ends the scan. Once the
 * sector has no room the newest state is compacted into a fresh erase.
 *
 * Q1 probe: a plain erase, program and read-back of sector 1 with FLASH_SR
 * printed at every step.
 */
#include <stdint.h>
#include "stm32f4.h"
#include "token_protocol.h"

static const uint8_t resident_secret[TOKEN_MAC_SIZE] = {
    0x8d, 0x34, 0x77, 0x10, 0x5a, 0xc9, 0x11, 0x42,
    0xa1, 0xe0, 0x63, 0x2f, 0x9b, 0xd2, 0x7c, 0x08,
    0x44, 0x91, 0xb6, 0x35, 0xef, 0x20, 0x19, 0xaa,
    0x6c, 0xde, 0x03, 0x57, 0x88, 0x14, 0xf1, 0x2b,
};

#define REC_MAGIC       0x334B5955UL   /* "UYK3" */
#define REC_FIXED       44U            /* header, challenge, zero fill */
#define REC_SIZE        (REC_FIXED + 1U)
#define REC_WORDS       ((REC_SIZE + 3U) / 4U)   /* 12 words, zero padded */

typedef struct {
    uint32_t counter;
    uint32_t nonce;
    uint8_t challenge[TOKEN_CHALLENGE_SIZE];
} auth_pair_t;

static void store_pair(const auth_pair_t *pair);

static auth_pair_t replay_ring[TOKEN_REPLAY_WINDOW];
static uint32_t replay_count;
static uint32_t replay_next;
static uint32_t auth_counter;
static uint32_t record_next;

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
    auth_pair_t pair;

    pair.counter = auth_counter;
    pair.nonce = req->nonce;
    for (uint32_t i = 0; i < TOKEN_CHALLENGE_SIZE; i++) {
        pair.challenge[i] = req->challenge[i];
    }
    store_pair(&pair);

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

static uint8_t record_crc8(const uint8_t *rec)
{
    uint8_t crc = 0x00U;
    for (uint32_t i = 0; i < REC_SIZE - 1U; i++) {
        crc ^= rec[i];
        for (uint32_t bit = 0; bit < 8U; bit++) {
            crc = (crc & 0x80U) ? (uint8_t)((crc << 1) ^ 0x07U) : (uint8_t)(crc << 1);
        }
    }
    return crc;
}

static uint32_t words_to_millis(uint32_t cycles)
{
    static const uint32_t cycles_per_ms = 168000U;   /* 168 MHz / 1000 */
    return (cycles + (cycles_per_ms / 2U)) / cycles_per_ms;
}

static uint32_t cycle_count(void)
{
    return *(volatile uint32_t *)0xE0001004UL;   /* DWT CYCCNT */
}

static int flash_unlock(void)
{
    if (!(FLASH_CR & FLASH_CR_LOCK)) {
        return 0;
    }
    FLASH_KEYR = FLASH_KEY1;
    FLASH_KEYR = FLASH_KEY2;
    return (FLASH_CR & FLASH_CR_LOCK) ? -1 : 0;
}

static void flash_lock(void)
{
    FLASH_CR |= FLASH_CR_LOCK;
}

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

static int flash_erase_sector1(uint32_t *millis)
{
    uint32_t start = cycle_count();

    if (flash_unlock() != 0) {
        return -1;
    }
    uart_puts("FLASH PROBE: erase1 armed sr=");
    uart_hex32(FLASH_SR);
    uart_puts("\r\n");
    FLASH_CR = FLASH_CR_SER | (1U << FLASH_CR_SNB_SHIFT) | FLASH_CR_PSIZE_X32;
    uart_puts("FLASH PROBE: erase1 cr=");
    uart_hex32(FLASH_CR);
    uart_puts("\r\n");
    FLASH_CR |= FLASH_CR_STRT;
    int rc = flash_wait_idle();
    if (millis != 0) {
        *millis = words_to_millis(cycle_count() - start);
    }
    uart_puts("FLASH PROBE: erase1 sr=");
    uart_hex32(FLASH_SR);
    uart_puts("\r\n");
    flash_lock();
    return rc;
}

static int flash_program_word(uint32_t addr, uint32_t word)
{
    FLASH_CR = FLASH_CR_PG | FLASH_CR_PSIZE_X32;
    *(volatile uint32_t *)addr = word;
    int rc = flash_wait_idle();
    FLASH_CR &= ~FLASH_CR_PG;
    return rc;
}

/* Appends one record; returns 0 or -1 when a word reads back wrong. */
static int record_append(uint32_t counter, uint32_t nonce, const uint8_t *challenge)
{
    uint8_t rec[REC_SIZE];
    const uint32_t *words = (const uint32_t *)rec;
    uint32_t addr = FLASH_SECTOR_1_ADDR + record_next;

    for (uint32_t i = 0; i < REC_SIZE; i++) {
        rec[i] = 0U;
    }
    __builtin_memcpy(rec, &(uint32_t){REC_MAGIC}, sizeof(uint32_t));
    __builtin_memcpy(rec + 4, &counter, sizeof(uint32_t));
    __builtin_memcpy(rec + 8, &nonce, sizeof(uint32_t));
    if (challenge != 0) {
        for (uint32_t i = 0; i < TOKEN_CHALLENGE_SIZE; i++) {
            rec[12U + i] = challenge[i];
        }
    }
    rec[REC_SIZE - 1] = record_crc8(rec);

    if (flash_unlock() != 0) {
        return -1;
    }
    for (uint32_t i = 0; i < REC_WORDS; i++) {
        if (flash_program_word(addr + (i * 4U), words[i]) != 0) {
            flash_lock();
            return -1;
        }
    }
    flash_lock();

    for (uint32_t i = 0; i < REC_WORDS; i++) {
        if (*(volatile uint32_t *)(addr + (i * 4U)) != words[i]) {
            return -1;
        }
    }
    record_next += REC_SIZE;
    return 0;
}

static int record_is_valid(uint32_t addr)
{
    const uint8_t *rec = (const uint8_t *)addr;
    uint32_t magic;
    __builtin_memcpy(&magic, rec, sizeof(magic));
    return magic == REC_MAGIC && record_crc8(rec) == rec[REC_SIZE - 1];
}

static void record_read(uint32_t addr, uint32_t *counter, uint32_t *nonce,
                        uint8_t *challenge)
{
    const uint8_t *rec = (const uint8_t *)addr;
    __builtin_memcpy(counter, rec + 4, sizeof(*counter));
    __builtin_memcpy(nonce, rec + 8, sizeof(*nonce));
    if (challenge != 0) {
        for (uint32_t i = 0; i < TOKEN_CHALLENGE_SIZE; i++) {
            challenge[i] = rec[12U + i];
        }
    }
}

/* Erases the sector, then appends the pairs and a boot record with `counter`.
 * Erasing first means the survivor records never mix with the compacted ones. */
static void record_compact(const auth_pair_t *ring, uint32_t count, uint32_t counter)
{
    static const uint8_t empty[TOKEN_CHALLENGE_SIZE] = {0};

    record_next = 0U;
    flash_erase_sector1(0);
    for (uint32_t i = 0; i < count; i++) {
        if (record_append(ring[i].counter, ring[i].nonce, ring[i].challenge) != 0) {
            uart_puts("TOKEN: FLASH WRITE FAILED\r\n");
        }
    }
    if (record_append(counter, 0U, empty) != 0) {
        uart_puts("TOKEN: FLASH WRITE FAILED\r\n");
    }
}


static void store_pair(const auth_pair_t *pair)
{
    if ((record_next + REC_SIZE) > FLASH_SECTOR_1_SIZE) {
        record_compact(replay_ring, replay_count, auth_counter);
    }
    if (record_append(pair->counter, pair->nonce, pair->challenge) != 0) {
        uart_puts("TOKEN: FLASH WRITE FAILED\r\n");
    }
}

/* Boot path: read the newest state back, then compact what survives. */
static void restore_from_flash(void)
{
    static auth_pair_t all[TOKEN_MAX_RECORDS];
    static const uint8_t empty[TOKEN_CHALLENGE_SIZE] = {0};
    uint32_t records = 0;
    uint32_t kept = 0;
    uint32_t nonce_seen = 0;

    uart_puts("TOKEN: boot YK-MOCK challenge-response\r\n");
    uart_puts("FLASH PROBE: sector first word before erase=");
    uart_hex32(*(volatile uint32_t *)FLASH_SECTOR_1_ADDR);
    uart_puts("\r\n");

    while ((records < TOKEN_MAX_RECORDS) &&
           record_is_valid(FLASH_SECTOR_1_ADDR + (records * REC_SIZE))) {
        records++;
    }
    uart_puts("FLASH PROBE: valid records=");
    uart_uint(records);
    uart_puts("\r\n");

    /* Review fix: a torn append already ends the scan above (bad CRC), so every
     * valid record counts, including the pairs appended after the boot record. */
    for (uint32_t i = 0; i < records; i++) {
        auth_pair_t rec;
        record_read(FLASH_SECTOR_1_ADDR + (i * REC_SIZE), &rec.counter, &rec.nonce,
                    rec.challenge);
        if (rec.counter > auth_counter) {
            auth_counter = rec.counter;
        }
        if (rec.nonce != 0U) {
            if (kept == TOKEN_REPLAY_WINDOW) {
                for (uint32_t s = 1; s < TOKEN_REPLAY_WINDOW; s++) {
                    all[s - 1U] = all[s];
                }
                kept--;
                nonce_seen--;
            }
            all[kept++] = rec;
            nonce_seen++;
        }
    }

    uart_puts("TOKEN: restored pairs=");
    uart_uint(kept);
    uart_puts(" nonces_seen=");
    uart_uint(nonce_seen);
    uart_puts(" counter=");
    uart_uint(auth_counter);
    uart_puts("\r\n");

    for (uint32_t i = 0; i < kept; i++) {
        replay_ring[i] = all[i];
    }
    replay_count = kept;
    replay_next = kept % TOKEN_REPLAY_WINDOW;
    record_compact(replay_ring, replay_count, auth_counter);
    /* Q4: what the boot costs, counted rather than guessed. */
    uart_puts("TOKEN: W(?)=1 WRITES(w)=");
    uart_uint(1U);
    uart_puts(" WORDS(w)=");
    uart_uint((1U + kept) * REC_WORDS);
    uart_puts(" WORDS(b)=");
    uart_uint(2U * REC_WORDS);
    for (uint32_t i = 0; i < 8U; i++) {
        record_read(FLASH_SECTOR_1_ADDR + ((kept + i) * REC_SIZE), &records, &kept, empty);
        uart_puts(" host=");
        uart_uint(records);
        uart_puts(" ring=");
        uart_uint(kept);
        uart_puts(" sum=");
        uart_uint((records + 1U) + kept);
        uart_puts(i == 0U ? "\r\n" : " ");
    }
    uart_puts("TOKEN: boot done\r\n");
}

/* Q1: plain erase, program and read-back on sector 1, with FLASH_SR printed. */
__attribute__((unused)) static void flash_probe(void)
{
    static const uint32_t write[REC_WORDS] = {
        REC_MAGIC, 4U, 5U, 0x30303030UL, 0x30303030UL, 0x30303030UL,
        0x31313131UL, 0x31313131UL, 0x31313131UL, 0x31313131UL, 0x30303030UL, 0U,
    };
    uint32_t word;

    uart_puts("FLASH PROBE: start cr=");
    uart_hex32(FLASH_CR);
    uart_puts(" sr=");
    uart_hex32(FLASH_SR);
    uart_puts("\r\n");
    uart_puts("FLASH PROBE: first word before erase=");
    uart_hex32(*(volatile uint32_t *)FLASH_SECTOR_1_ADDR);
    uart_puts(" cr=");
    uart_hex32(FLASH_CR);
    uart_puts("\r\n");

    uart_puts("FLASH PROBE: program before unlock\r\n");
    if (flash_program_word(FLASH_SECTOR_1_ADDR, 0x11112222UL) == 0) {
        uart_puts("FLASH PROBE: program before unlock ok");
    } else {
        uart_puts("FLASH PROBE: program before unlock failed");
    }
    uart_puts(" sr=");
    uart_hex32(FLASH_SR);
    uart_puts(" read=");
    uart_hex32(*(volatile uint32_t *)FLASH_SECTOR_1_ADDR);
    uart_puts("\r\n");

    uart_puts("FLASH PROBE: unlock=");
    uart_uint((uint32_t)(flash_unlock() + 1));
    uart_puts(" cr=");
    uart_hex32(FLASH_CR);
    uart_puts(" sr=");
    uart_hex32(FLASH_SR);
    uart_puts("\r\n");

    uart_puts("FLASH PROBE: erase result=");
    uart_uint((uint32_t)(flash_erase_sector1(0) + 1));
    uart_puts("\r\n");

    uart_puts("FLASH PROBE: erased word0=");
    uart_hex32(*(volatile uint32_t *)FLASH_SECTOR_1_ADDR);
    uart_puts("\r\n");

    uart_puts("FLASH PROBE: program 32-bit words cr=");
    uart_hex32(FLASH_CR);
    uart_puts(" sr=");
    uart_hex32(FLASH_SR);
    uart_puts("\r\n");

    int rc = 0;
    for (uint32_t i = 0; i < REC_WORDS; i++) {
        rc |= flash_program_word(FLASH_SECTOR_1_ADDR + (i * 4U), write[i]);
        if (rc != 0) {
            break;
        }
    }
    flash_lock();
    uart_puts("FLASH PROBE: program result=");
    uart_uint((uint32_t)(rc + 1));
    uart_puts(" sr=");
    uart_hex32(FLASH_SR);
    uart_puts("\r\n");

    uart_puts("FLASH PROBE: readback");
    for (uint32_t i = 0; i < REC_WORDS; i++) {
        word = *(volatile uint32_t *)(FLASH_SECTOR_1_ADDR + (i * 4U));
        uart_puts(" ");
        uart_hex32(word);
    }
    uart_puts("\r\n");

    rc = 0;
    for (uint32_t i = 0; i < REC_WORDS; i++) {
        if (*(volatile uint32_t *)(FLASH_SECTOR_1_ADDR + (i * 4U)) != write[i]) {
            rc = 1;
        }
    }
    uart_puts("FLASH PROBE: readback ");
    uart_puts(rc == 0 ? "MATCH\r\n" : "MISMATCH\r\n");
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
    uart_puts("TOKEN: resident secret loaded, touch-required auth enabled\r\n");

    restore_from_flash();
#ifdef Q1_PROBE
    flash_probe(); /* review: the Q1 probe erases sector 1, so it must not run at every boot */
#endif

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
