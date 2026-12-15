/*
 * SkyPatch spike firmware: one binary, the experiment word says what it does.
 *
 * The Renode script writes the experiment word to ROLE_ADDR after LoadELF and
 * the app prints it as its first line. The word is read on every call of
 * experiment(), so a script can rewrite it and reset the machine to run a
 * second experiment with the same flash contents (that is the `cut` run).
 *
 * Trusted code never busy-waits: every operation logs one line on USART2 with
 * the virtual time and the cycle count, so a poll loop shows up in the logs.
 * The pattern chunks start at slot offset 0x400: chunk 0 is a 1 KiB vector header
 * (records named by tag) and the pattern is byte = (offset * 7 + 3) & 0xFF over the
 * offset inside the pattern. Every chunk starts with its generation, so a chunk the
 * power cut hit stays recognisable afterwards.
 */

#include <stdarg.h>
#include <stdlib.h>
#include <string.h>

#include <zephyr/devicetree.h>
#include <zephyr/drivers/counter.h>
#include <zephyr/drivers/flash.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/crc.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

#include <psa/crypto.h>

#define ROLE_ADDR 0x080FC000u
#define MARK_ADDR (ROLE_ADDR + 4u)
#define EXP_SHIFT 16
#define EXP_MASK 0xFFu

#define FLASH_BASE 0x08000000u
#define RAM_START 0x20000000u
#define RAM_END 0x20020000u
#define ADDR_BIAS RAM_START /* slot vectors carry RAM addresses, links carry flash ones */
#define SLOT_A_BASE 0x08020000u
#define SLOT_B_BASE 0x08040000u
#define SELECTOR_ADDR 0x08004000u

#define CANARY_ADDR 0x2001FFE0u
#define CANARY 0x5A17CAFEu

/* Slot index 0 = slot A at sector 5, 1 = slot B at sector 6. */
#define slot_base(index) (SLOT_A_BASE + (index) * (SLOT_B_BASE - SLOT_A_BASE))
#define slot_addr(index, offset) (slot_base(index) + (offset))
#define slots_end(slot_count) slot_base(slot_count)

/* Pattern chunks start at 0x100: the image header of the SAME flash fills 0..0xFF. */
#define PATTERN_CHUNK 1u
#define CHUNK_BYTES 1024u /* chunk 0 is the 1 KiB vector header: TLV records + pattern byte */
#define CHUNKS 512u
#define PATTERN_BYTES (CHUNKS * CHUNK_BYTES)
#define PATTERN_OFFSET (PATTERN_CHUNK * CHUNK_BYTES)
#define HEADER_WORDS (CHUNK_BYTES / 4u)
#define CRC_BYTES 4u
#define READ_BLOCK 4096u

#define FLASH_SECTOR_BYTES 0x1000u
#define SECTOR_1_ADDR 0x08004000u
/* The devicetree has one 16 KiB page size (sectors 0-3); a larger erase is two pages. */
#define SECTOR_1_BYTES 0x4000u
#define RAM_PROGRESS_ADDR 0x2001FFD0u /* the cut run resets the RAM, so it counts chunks here */
#define SECTOR_5_ADDR 0x08020000u
#define SECTOR_5_BYTES 0x20000u
#define SECTOR_11_ADDR 0x080E0000u
#define SLOT_5_TAIL 0x08030000u /* write sink at slot A + 0x10000 inside sector 5 */

/* 0 = every probe, 1..6 = one group (TEST_STEP; the build cannot pass defines). */
#define TEST_STEP 0u
#define DUMP_CHUNKS 32u
#define DUMP_WORDS 4u
#define DIGEST_BYTES 32u
#define SHA_BYTES (60u * 1024u)
#define SIGNATURE_BYTES 64u
#define ECDSA_SIGNATURE_BYTES SIGNATURE_BYTES
#define PUBLIC_KEY_BYTES 65u
#define RSA_SIGNATURE_BYTES 256u
#define RSA_MODULUS_BYTES 256u
#define TLV_WORDS (CHUNK_BYTES / 4u)
#define TAG_DIGEST 0x32914D44u  /* "DIG\xc2" little endian */
#define TAG_ECDSA 0x45474953u   /* "SIGE" */
#define TAG_PUBKEY 0x454B5550u  /* "PUKE" */
#define TAG_RSA_SIG 0x52474953u /* "SIGR" */
#define TAG_RSA_N 0x52435550u   /* "PUCR" */
#define BADGE_BASE 0x08080000u
#define TICK_MS 1000
#define BOOT_TICKS 5u

#define EXP_FLASH 1u
#define EXP_CUT 2u
#define EXP_BOOT 3u
#define EXP_CRYPTO 4u
#define EXP_DUMP 5u

#define READ_BLOCK 4096u
#define EXP_BOOT_HOLD_S 3u

static const struct device *const flash_dev = DEVICE_DT_GET(DT_CHOSEN(zephyr_flash_controller));
#define SLOT_MASK 0xFFFFu
#define SLOT_INDEX_SHIFT 8

static uint32_t flash_end;

/*
 * The flash API counts offsets from the start of the flash device, the linker and the
 * boot chain use CPU addresses: every address goes through foff() on its way into the API.
 * Memory-mapped reads keep the CPU address.
 */
static inline off_t foff(uint32_t addr)
{
    return (off_t)(addr - FLASH_BASE);
}

/* An offset counted from the flash start (base 0) is already in the API's unit. */
static inline off_t devoff(uint32_t offset)
{
    return (off_t)offset;
}

static uint32_t experiment(void)
{
    return (*(volatile uint32_t *)ROLE_ADDR >> EXP_SHIFT) & EXP_MASK;
}

/* Where this machine's slot area is: index in the role word, base from the board. */
static void locate_slots(void)
{
    uint32_t word = *(volatile uint32_t *)ROLE_ADDR;
    uint32_t base = word & SLOT_MASK;
    uint32_t index = (word >> SLOT_INDEX_SHIFT) & SLOT_MASK;

    /* flash_end is the CPU address; only the API calls behind it wrap it. */
    if (base >= RAM_START) {
        flash_end = base - ADDR_BIAS;
    } else if (index >= 2u) {
        flash_end = slot_base(index);
    } else {
        flash_end = slots_end(2u);
    }
}

static uint64_t now_us(void)
{
    return k_cyc_to_us_floor64(k_cycle_get_64());
}

static void log_line(const char *fmt, ...)
{
    va_list args;

    printk("t_us=%llu ", now_us());
    va_start(args, fmt);
    vprintk(fmt, args);
    va_end(args);
    printk("\n");
}

static uint8_t pattern(uint32_t offset)
{
    return (uint8_t)((offset * 7u + 3u) & 0xFFu);
}

static bool is_pattern(uint32_t offset, uint8_t byte)
{
    uint32_t generation = 0;
    uint32_t chunk = offset / CHUNK_BYTES;

    if (offset < PATTERN_OFFSET) {
        return false;
    }
    /* Only a chunk written in this boot carries a generation; the others stay as written. */
    (void)flash_read(flash_dev, foff(slot_addr(0, chunk * CHUNK_BYTES)), &generation, sizeof(generation));
    return generation != 0xFFFFFFFFu && byte == pattern(offset);
}

/* Where the image link is decides the slot (a function pointer is an address in flash). */
static char running_slot(void)
{
    uint32_t pc = (uint32_t)(uintptr_t)&log_line;

    if (pc >= SLOT_B_BASE) {
        return 'B';
    }
    if (pc >= SLOT_A_BASE) {
        return 'A';
    }
    return '?';
}

/* The boot chain has no UART log of the bootloader: the marker word says what ran. */
static void mark_running(void)
{
    *(volatile uint32_t *)MARK_ADDR = 0xA11C0000u | (uint32_t)running_slot();
}

/* Before the RAM clear of a power cut on Renode: the warm `cpu Reset` of the boot run
 * keeps RAM, so the app knows it already ran in this chain and must not rerun its app
 * body (it would return from main and spin, or hold the second boot). */
static bool warm_rerun(void)
{
    if (experiment() == EXP_BOOT) {
        return false;
    }
    if (*(volatile uint32_t *)CANARY_ADDR != CANARY) {
        return false;
    }
    log_line("warm_reset_rerun");
    return true;
}

/*
 * An image moved by a slot offset still points its SCB->VTOR at the base-build
 * address, where nothing runs; point it at this image's vector table. STM32F4 has 98
 * vectors (392 bytes): the table must sit on a 512-byte boundary, and 0x20100 is one.
 */
static void point_vtor(void)
{
    uint32_t here = ((uint32_t)(uintptr_t)&point_vtor) & ~(0x200u - 1u);

    if ((*(volatile uint32_t *)0xE000ED08u) != here) {
        log_line("vtor_restore from=0x%08x", *(volatile uint32_t *)0xE000ED08u);
        *(volatile uint32_t *)0xE000ED08u = here;
    }
}

/*
 * Chunk layout: generation, word 0x10..0xBF, crc32 of the chunk, 0xFF, pattern.
 * The generation word stays 0xFFFFFFFF in a chunk that is not being written now.
 */
static void chunk_fill(uint8_t *chunk, uint32_t index)
{
    uint32_t generation = index + 1u;
    uint32_t offset = index * CHUNK_BYTES;

    uint32_t payload = HEADER_WORDS + CRC_BYTES;

    memset(chunk, 0xFF, payload);
    memcpy(chunk, &generation, sizeof(generation));
    for (uint32_t i = payload; i < CHUNK_BYTES; i++) {
        chunk[i] = pattern(offset + i);
    }
    uint32_t crc = crc32_ieee(chunk, HEADER_WORDS);
    memcpy(chunk + HEADER_WORDS, &crc, sizeof(crc));
}

/* Flash error flags: 1 offset, 2 write protection, 3 slot limit, 4 driver, 5 buffer alignment. */
static void note_driver_error(int rc)
{
    log_line("last_driver_error=%d", rc);
}

/* Takes the CPU address, like the call sites: every CPU address of this file goes
 * through foff() here or at the call, the flash API only ever sees an offset. The
 * base-0 call sites pass a device offset and come through the devoff() sibling. */
static int probe(uint32_t addr, const void *buf, size_t len,
                 int (*op)(const struct device *, off_t, const void *, size_t))
{
    int rc = op(flash_dev, foff(addr), buf, len);

    log_line("rc=%d", rc);
    if (rc) {
        note_driver_error(rc);
    }
    return rc;
}

static int run_flash(void)
{
    static uint8_t chunk[CHUNK_BYTES] __aligned(4);
    uint32_t mismatches = 0;
    int rc;

    if (!device_is_ready(flash_dev)) {
        log_line("flash_not_ready");
        return 1;
    }

    /* One probe at a time, so `DEBUG_ONLY` can split the steps: /tmp/b is the
     * review's build dir, run_spike.sh TEST_STEP=b sets it without building. */
    if (TEST_STEP > 0) {
        log_line("test_step=%u", TEST_STEP);
    }

    for (uint32_t sector = 0; sector < 2u; sector++) {
        off_t off = sector ? foff(SECTOR_5_ADDR) : foff(SECTOR_1_ADDR);
        size_t len = sector ? SECTOR_5_BYTES : SECTOR_1_BYTES;
        uint64_t t0 = now_us();
        uint64_t c0 = k_cycle_get_64();

        if (TEST_STEP != 0u && TEST_STEP != 1u) {
            break;
        }
        rc = flash_erase(flash_dev, off, len);
        log_line("erase sector=%u len=%zu rc=%d dur_us=%llu cycles=%llu",
                 sector ? 5 : 1, len, rc, now_us() - t0, k_cycle_get_64() - c0);
        if (rc) {
            note_driver_error(rc);
        }
    }

    if (TEST_STEP != 0u && TEST_STEP != 2u) {
        log_line("flash_end");
        return 0;
    }

    if (TEST_STEP != 0u && TEST_STEP != 3u && TEST_STEP != 4u) {
        log_line("flash_end");
        return 0;
    }

    for (uint32_t index = 0; index < CHUNKS; index++) {
        uint64_t t0 = now_us();
        uint64_t c0 = k_cycle_get_64();

        chunk_fill(chunk, index);
        rc = flash_write(flash_dev, foff(slot_addr(0, (off_t)index * CHUNK_BYTES)), chunk, CHUNK_BYTES);
        log_line("write chunk=%u rc=%d dur_us=%llu cycles=%llu", index, rc, now_us() - t0,
                 k_cycle_get_64() - c0);
        if (rc) {
            note_driver_error(rc);
        }
    }

    if (TEST_STEP == 0u || TEST_STEP == 4u) {
        for (uint32_t index = 0; index < CHUNKS; index++) {
            rc = flash_read(flash_dev, foff(slot_addr(0, (off_t)index * CHUNK_BYTES)), chunk, CHUNK_BYTES);
            if (rc) {
                log_line("read chunk=%u rc=%d", index, rc);
                continue;
            }
            for (uint32_t i = 0; i < CHUNK_BYTES; i++) {
                mismatches += chunk[i] != pattern(index * CHUNK_BYTES + i);
            }
        }
        log_line("readback mismatches=%u", mismatches);
    }

    if (TEST_STEP != 0u && TEST_STEP != 5u) {
        log_line("flash_end");
        return 0;
    }

    /* 0 to 1 without erase, on sector 1 which was just erased. */
    static const uint8_t zero = 0x00;
    static const uint8_t ones = 0xFF;
    static const uint8_t square = 0x77;
    static const uint8_t bytes[4] = {0x00, 0x00, 0xF0, 0x0F};
    uint8_t back = 0x5A;
    uint8_t word_back[4] = {0, 0, 0, 0};
    int rc_free = probe(SECTOR_1_ADDR, &zero, 1, flash_write);
    int rc_back = probe(SECTOR_1_ADDR, &ones, 1, flash_write);
    int rc_zero = probe(SECTOR_1_ADDR, &zero, 1, flash_write);
    (void)flash_read(flash_dev, foff(SECTOR_1_ADDR), &back, 1);
    log_line("byte_0to1 first_rc=%d second_rc=%d byte=0x%02x", rc_free, rc_back, back);
    log_line("byte_1to0 rc=%d", rc_zero);

    /* The same on a 32-bit word: 0x00000000 over 0x0000F00F. */
    int rc_word = probe(SECTOR_1_ADDR + 4u, bytes, 4, flash_write);
    int rc_word_back = probe(SECTOR_1_ADDR + 4u, &bytes[1], 4, flash_write);
    (void)flash_read(flash_dev, foff(SECTOR_1_ADDR + 4u), word_back, 4);
    log_line("word_0to1 first_rc=%d second_rc=%d word=%02x%02x%02x%02x", rc_word, rc_word_back,
             word_back[3], word_back[2], word_back[1], word_back[0]);

    /* Off-partition offsets: write into the raw device area only the slot partition lacks. */
    int rc_low = probe(devoff(0u), &zero, 1, flash_write);
    int rc_high = probe(flash_end, &zero, 1, flash_write);
    log_line("off_partition low_rc=%d high_rc=%d", rc_low, rc_high);

    static const uint8_t odd[3] = {1, 2, 3};
    static uint8_t aligned[8] __aligned(4);
    int rc_odd = probe(SLOT_5_TAIL, odd, 3, flash_write);
    int rc_aligned = probe(SLOT_5_TAIL, aligned, sizeof(aligned), flash_write); /* zeros over zeros */
    log_line("buffers odd_rc=%d aligned_rc=%d", rc_odd, rc_aligned);

    /* Program over erased bytes: the parameter block sector 11 is not in the partition. */
    uint32_t sector11 = 0x080E0000u;
    int rc_eleven = probe(sector11, &zero, 1, flash_write);
    log_line("sector11 write_without_erase rc=%d", rc_eleven);

    log_line("flash_end");
    return 0;
}

static int run_cut(void)
{
    static uint8_t chunk[CHUNK_BYTES] __aligned(4);
    uint32_t *chunk_no = (uint32_t *)RAM_PROGRESS_ADDR;

    log_line("ram_canary set=0x%08x", CANARY);
    if (warm_rerun()) {
        return 0;
    }
    *(volatile uint32_t *)CANARY_ADDR = CANARY;
    *chunk_no = 0u;

    int rc = flash_erase(flash_dev, foff(SECTOR_5_ADDR), SECTOR_5_BYTES + SECTOR_5_BYTES);
    log_line("erase_slots rc=%d", rc);
    printk("PATTERN_START\n");
    for (;;) {
        uint32_t index = (*chunk_no)++;

        log_line("CHUNK %u", index);
        chunk_fill(chunk, index);
        int wrc = flash_write(flash_dev, foff(SECTOR_5_ADDR + (off_t)index * CHUNK_BYTES), chunk, CHUNK_BYTES);
        log_line("chunk_done %u rc=%d", index, wrc);
        k_sleep(K_TICKS(1)); /* the script counts CHUNK lines: one chunk per virtual tick */
    }
}

/* Same byte every 8 bytes; two patterns differ only in bits the other pattern did not set. */
static void scramble(uint8_t *block, uint32_t offset, uint32_t salt)
{
    for (uint32_t i = 0; i < READ_BLOCK; i++) {
        block[i] = (uint8_t)(((offset + i) * 7u + 3u) ^ (i >> 3) ^ salt);
    }
}

/* The header chunk of tools/make_sig.py is two tag/length records; buf holds one chunk. */
static bool find_record(uint32_t tag, const uint8_t *buf, const uint8_t **payload, uint32_t *length)
{
    for (uint32_t i = 0; i + 1 < TLV_WORDS; i += 2) {
        uint32_t word = (uint32_t)buf[i * sizeof(uint32_t)] |
                        (uint32_t)buf[i * sizeof(uint32_t) + 1] << 8 |
                        (uint32_t)buf[i * sizeof(uint32_t) + 2] << 16 |
                        (uint32_t)buf[i * sizeof(uint32_t) + 3] << 24;

        if (word != tag) {
            continue;
        }
        const uint8_t *length_at = buf + (i + 1) * sizeof(uint32_t);
        *length = (uint32_t)length_at[0] | (uint32_t)length_at[1] << 8 |
                  (uint32_t)length_at[2] << 16 | (uint32_t)length_at[3] << 24;
        *payload = length_at + sizeof(uint32_t);
        return *length <= CHUNK_BYTES - (i + 2) * sizeof(uint32_t);
    }
    return false;
}

static int run_crypto(void)
{
    static uint8_t buffer[READ_BLOCK] __aligned(4);
    static uint8_t header[CHUNK_BYTES] __aligned(4);
    static uint8_t wrong[READ_BLOCK] __aligned(4);
    static uint8_t computed[DIGEST_BYTES];
    static uint8_t digest[DIGEST_BYTES];
    uint8_t signature[ECDSA_SIGNATURE_BYTES];
    const uint8_t *signature_at;
    const uint8_t *public_key;
    uint32_t signature_len = 0;
    uint32_t public_len = 0;
    uint8_t *modulus = NULL;
    const uint8_t *rsa_signature;
    uint32_t rsa_signature_len = 0;
    uint32_t rsa_modulus_len = 0;
    uint64_t c0;
    uint64_t t0;
    size_t digest_len = 0;
    int sha_rc;
    int verify_rc;
    int rsa_rc;

    psa_crypto_init();
    (void)flash_read(flash_dev, foff(slot_addr(0, 0)), header, sizeof(header));
    find_record(TAG_DIGEST, header, &public_key, &public_len);
    bool have_digest = public_len == DIGEST_BYTES;

    if (have_digest) {
        memcpy(digest, public_key, DIGEST_BYTES);
    }
    if (find_record(TAG_ECDSA, header, &signature_at, &signature_len) && signature_len == ECDSA_SIGNATURE_BYTES) {
        memcpy(signature, signature_at, ECDSA_SIGNATURE_BYTES);
    }
    find_record(TAG_PUBKEY, header, &public_key, &public_len);
    log_line("vector digest=%d sig=%u pub=%u", have_digest, signature_len, public_len);

    /* Hash the 60 KiB after chunk 0; the signature is over their digest. */
    psa_hash_operation_t shasum = psa_hash_operation_init();
    t0 = now_us();
    c0 = k_cycle_get_64();
    sha_rc = (int)psa_hash_setup(&shasum, PSA_ALG_SHA_256);
    for (uint32_t offset = 0; sha_rc == 0 && offset < SHA_BYTES; offset += READ_BLOCK) {
        size_t len = MIN(READ_BLOCK, SHA_BYTES - offset);

        sha_rc = flash_read(flash_dev, foff(slot_addr(0, PATTERN_OFFSET)) + offset, buffer, len) < 0
            ? -1
            : (int)psa_hash_update(&shasum, buffer, len);
    }
    sha_rc = sha_rc ? sha_rc : (int)psa_hash_finish(&shasum, computed, sizeof(computed), &digest_len);
    log_line("sha256 bytes=%u rc=%d digest_match=%d cycles=%llu dur_us=%llu", SHA_BYTES, sha_rc,
             sha_rc == 0 && memcmp(computed, digest, DIGEST_BYTES) == 0,0,
             now_us() - t0);

    psa_key_attributes_t attributes = PSA_KEY_ATTRIBUTES_INIT;
    psa_key_id_t key = 0;

    psa_set_key_type(&attributes, PSA_KEY_TYPE_ECC_PUBLIC_KEY(PSA_ECC_FAMILY_SECP_R1));
    psa_set_key_bits(&attributes, 256);
    psa_set_key_usage_flags(&attributes, PSA_KEY_USAGE_VERIFY_HASH);
    psa_set_key_algorithm(&attributes, PSA_ALG_ECDSA(PSA_ALG_SHA_256));
    t0 = now_us();
    c0 = k_cycle_get_64();
    /* Import rejects anything that is not a 65-byte uncompressed point, so a missing
     * PUKE record fails the import instead of being read past the header chunk. */
    int key_rc = public_len == PUBLIC_KEY_BYTES
        ? (int)psa_import_key(&attributes, public_key, public_len, &key)
        : -1;
    verify_rc = key_rc ? key_rc : (int)psa_verify_hash(key, PSA_ALG_ECDSA(PSA_ALG_SHA_256), digest,
                                                      DIGEST_BYTES, signature, signature_len);
    log_line("ecdsa_p256 key_rc=%d verify_rc=%d cycles=%llu dur_us=%llu", key_rc, verify_rc,
             k_cycle_get_64() - c0, now_us() - t0);
    psa_destroy_key(key);

    /* The same verify on other bytes: same cost, wrong verdict. */
    psa_hash_operation_t again = psa_hash_operation_init();
    scramble(wrong, 0, 0x01u);
    (void)psa_hash_setup(&again, PSA_ALG_SHA_256);
    (void)psa_hash_update(&again, wrong, READ_BLOCK);
    (void)psa_hash_finish(&again, wrong, DIGEST_BYTES, &digest_len);

    if (find_record(TAG_RSA_N, header, &public_key, &rsa_modulus_len)) {
        modulus = malloc(RSA_MODULUS_BYTES);
        memset(modulus, 0, RSA_MODULUS_BYTES);
        if (rsa_modulus_len <= RSA_MODULUS_BYTES) {
            memcpy(modulus + RSA_MODULUS_BYTES - rsa_modulus_len, public_key, rsa_modulus_len);
        }
    }
    if (!find_record(TAG_RSA_SIG, header, &rsa_signature, &rsa_signature_len)) {
        rsa_signature = NULL;
    }

    psa_key_attributes_t rsa_attributes = PSA_KEY_ATTRIBUTES_INIT;
    psa_key_id_t rsa = 0;

    psa_set_key_type(&rsa_attributes, PSA_KEY_TYPE_RSA_PUBLIC_KEY);
    psa_set_key_bits(&rsa_attributes, 2048);
    psa_set_key_usage_flags(&rsa_attributes, PSA_KEY_USAGE_VERIFY_HASH);
    psa_set_key_algorithm(&rsa_attributes, PSA_ALG_RSA_PKCS1V15_SIGN(PSA_ALG_SHA_256));
    t0 = now_us();
    c0 = k_cycle_get_64();
    /* The RSA records are the last ones of make_sig.py: anything but a full modulus
     * under the last tag means they went to the 0xFF filler. */
    bool rsa_filled = modulus == NULL ||
                      (rsa_modulus_len < RSA_MODULUS_BYTES && public_key + rsa_modulus_len == modulus + RSA_MODULUS_BYTES);
    int rsa_key_rc = rsa_filled ? -2 : (int)psa_import_key(&rsa_attributes, modulus, RSA_MODULUS_BYTES, &rsa);
    /* wrong[] holds the SHA-256 of other bytes: a PKCS#1 v1.5 verify hashes them in turn. */
    rsa_rc = rsa_key_rc ? rsa_key_rc
                        : (int)psa_verify_hash(rsa, PSA_ALG_RSA_PKCS1V15_SIGN(PSA_ALG_SHA_256), wrong,
                                               DIGEST_BYTES, rsa_signature, rsa_signature_len);
    log_line("rsa2048 key_rc=%d verify_rc=%d cycles=%llu dur_us=%llu", rsa_key_rc, rsa_rc,
             k_cycle_get_64() - c0, now_us() - t0);
    psa_destroy_key(rsa);
    free(modulus);
    log_line("crypto_end");
    return 0;
}

static int run_dump(void)
{
    static uint8_t block[READ_BLOCK] __aligned(4);
    char text[512];
    uint32_t bad_words = 0;
    uint32_t first_bad = 0xFFFFFFFFu;
    uint32_t violations = 0;
    uint32_t generation = 0;
    uint32_t generations = 0;
    uint8_t header_sig[4];
    int len;

    len = snprintf(text, sizeof(text), "gen:");
    for (uint32_t index = 0; index < DUMP_CHUNKS; index++) {
        uint32_t word = 0;
        (void)flash_read(flash_dev, foff(slot_addr(0, (off_t)index * CHUNK_BYTES)), &word, sizeof(word));
        if (index >= PATTERN_CHUNK) {
            if (word == 0xFFFFFFFFu) {
                continue;
            }
            bad_words += word != index + 1u;
            generation = word;
            generations++;
        }
        if (len + 16 < (int)sizeof(text)) {
            len += snprintf(text + len, sizeof(text) - len, " %u:%08x", index, word);
        }
    }
    log_line("ram_canary read=0x%08x expect=0x%08x role=0x%08x", *(volatile uint32_t *)CANARY_ADDR, CANARY,
             *(volatile uint32_t *)ROLE_ADDR);
    log_line("readback generations=%u bad_words=%u%s", generations, bad_words, text);

    (void)flash_read(flash_dev, foff(slot_addr(0, 0)), header_sig, sizeof(header_sig));
    /* Every pattern byte, so a chunk written over the pattern cannot hide behind its head. */
    for (uint32_t offset = 0; offset < PATTERN_BYTES; offset += READ_BLOCK) {
        if (flash_read(flash_dev, foff(slot_addr(0, offset)), block, READ_BLOCK) < 0) {
            break;
        }
        for (uint32_t i = 0; i < READ_BLOCK; i++) {
            if (!is_pattern(offset + i, block[i])) {
                violations++;
                if (offset + i >= PATTERN_CHUNK * CHUNK_BYTES) {
                    first_bad = MIN(first_bad, offset + i);
                }
            }
        }
    }
    log_line("first_nonpattern=%d violations=%u gen_last=%u",
             first_bad == 0xFFFFFFFFu ? -1 : (int)(first_bad - PATTERN_CHUNK * CHUNK_BYTES), violations,
             generation);
    log_line("SIG %02x%02x%02x%02x", header_sig[0], header_sig[1], header_sig[2], header_sig[3]);
    log_line("dump_end");
    return 0;
}

static void tick_expiry(struct k_timer *timer)
{
    static uint32_t ticks;

    ARG_UNUSED(timer);
    log_line("TICK %u", ++ticks);
}

K_TIMER_DEFINE(tick_timer, tick_expiry, NULL);

/* Q3: keep the SECONDS semaphore from an ISR so the ticks move even if the timer is broken. */
static void seconds_isr(const struct device *dev, void *user)
{
    ARG_UNUSED(dev);
    k_sem_give((struct k_sem *)user);
}

static int run_boot(void)
{
    static struct k_sem seconds;
    uint32_t ticks = 0;

    k_sem_init(&seconds, 0, K_SEM_MAX_LIMIT);
    k_timer_start(&tick_timer, K_MSEC(TICK_MS), K_MSEC(TICK_MS));
    const struct device *rtc = DEVICE_DT_GET_OR_NULL(DT_NODELABEL(rtc));
    if (rtc != NULL && device_is_ready(rtc)) {
        struct counter_top_cfg top = {.ticks = 1u, .callback = seconds_isr, .user_data = &seconds};

        counter_set_top_value(rtc, &top);
    }
    while (ticks < BOOT_TICKS) {
        if (k_sem_take(&seconds, K_MSEC(1000)) == 0) {
            log_line("SECONDS %u", ++ticks);
        } else {
            log_line("seconds_wait_timeout");
        }
    }
    log_line("boot_hold_done");
    return 0;
}


int main(void)
{
    uint32_t exp = experiment();

    if (warm_rerun()) {
        return 0;
    }
    locate_slots();
    mark_running();
    point_vtor();
    printk("APP slot=%c t_us=%llu exp=%u\n", running_slot(), now_us(), exp);
    switch (exp) {
    case EXP_FLASH:
        return run_flash();
    case EXP_CUT:
        return run_cut();
    case EXP_BOOT:
        if (IS_ENABLED(CONFIG_COUNTER)) {
            return run_boot();
        }
        return 0;
    case EXP_CRYPTO:
        return run_crypto();
    case EXP_DUMP:
        return run_dump();
    default:
        log_line("unknown_exp %u", exp);
        return 1;
    }
}

