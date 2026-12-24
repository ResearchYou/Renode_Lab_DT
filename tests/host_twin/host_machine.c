/* One emulated machine for tests/host_twin.py: tag main.c or gateway main.c with
 * host stand-ins for flash, time and BLE.
 *
 *   tag:     PROG RUN_MS JOURNAL_FILE AIR_FILE SEED_LOW SEED_HIGH SECTOR ROLE RAM_FILE
 *            The journal and the last page of the RAM are at their real addresses, loaded
 *            from the files at the start and stored at the end.
 *            AIR_FILE gets "ms hex" for every change of the advertisement.
 *   gateway: PROG RUN_MS PACKET_FILE - 0 0 SECTOR ID -
 *            PACKET_FILE holds "ms address hex" lines sorted by time. */
#define _GNU_SOURCE
#include <stdlib.h>
#include <sys/mman.h>
#include <zephyr/kernel.h>

#define JOURNAL_BASE 0x000FD000u
#define JOURNAL_SIZE 8192u
#define CONFIG_BASE 0x000FF000u
#define RAM_PAGE 0x2003F000u
#define RAM_PAGE_SIZE 4096u

int machine_main(void);

static uint32_t now_ms;
static uint32_t run_ms;
static uint8_t *const journal = (uint8_t *)(uintptr_t)JOURNAL_BASE;
static uint8_t *const ram_page = (uint8_t *)(uintptr_t)RAM_PAGE;
static uint32_t config[5] = {0x47484F53u};
static const char *journal_path;
static const char *ram_path;
static FILE *air;
static bt_le_scan_cb_t *scan_cb;

static void store(const char *path, const uint8_t *data, size_t size)
{
    FILE *file = fopen(path, "wb");
    if (file == NULL || fwrite(data, 1, size, file) != size) {
        abort();
    }
    fclose(file);
}

static void load(const char *path, uint8_t *address, size_t size)
{
    void *const got = mmap(address, size, PROT_READ | PROT_WRITE,
                           MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
    FILE *file = fopen(path, "rb");
    if (got != address || file == NULL || fread(address, 1, size, file) != size) {
        abort();
    }
    fclose(file);
}

static void finish(void)
{
    if (journal_path != NULL) {
        store(journal_path, journal, JOURNAL_SIZE);
        store(ram_path, ram_page, RAM_PAGE_SIZE);
        fclose(air);
    }
    fflush(stdout);
    exit(0);
}

uint32_t sys_read32(uintptr_t address)
{
    return address >= CONFIG_BASE && address < CONFIG_BASE + sizeof(config)
               ? config[(address - CONFIG_BASE) / 4u]
               : UINT32_MAX;
}

uint8_t sys_read8(uintptr_t address) { return journal[address - JOURNAL_BASE]; }

void sys_write8(uint8_t value, uintptr_t address)
{
    journal[address - JOURNAL_BASE] = value;
}

int bt_enable(void *ready)
{
    (void)ready;
    return 0;
}

int bt_le_adv_update_data(const struct bt_data *ad, size_t ad_len,
                          const struct bt_data *sd, size_t sd_len)
{
    (void)ad_len;
    (void)sd;
    (void)sd_len;
    fprintf(air, "%u ", now_ms);
    for (size_t index = 0; index < ad->data_len; ++index) {
        fprintf(air, "%02x", ad->data[index]);
    }
    fputc('\n', air);
    return 0;
}

int bt_le_adv_start(int param, const struct bt_data *ad, size_t ad_len,
                    const struct bt_data *sd, size_t sd_len)
{
    (void)param;
    return bt_le_adv_update_data(ad, ad_len, sd, sd_len);
}

int bt_le_scan_start(const struct bt_le_scan_param *param, bt_le_scan_cb_t *cb)
{
    (void)param;
    scan_cb = cb;
    return 0;
}

void bt_data_parse(struct net_buf_simple *data,
                   bool (*parse)(struct bt_data *data, void *user), void *user)
{
    struct bt_data item = {BT_DATA_MANUFACTURER_DATA, (uint8_t)data->len, data->data};
    (void)parse(&item, user);
}

int bt_addr_le_cmp(const bt_addr_le_t *a, const bt_addr_le_t *b)
{
    return memcmp(a, b, sizeof(*a));
}

void bt_addr_le_copy(bt_addr_le_t *to, const bt_addr_le_t *from) { *to = *from; }

/* Hands the gateway every packet up to the end of its sleep. */
static void receive_until(uint32_t end_ms)
{
    static bool pending;
    static uint32_t at;
    static unsigned int address;
    static char hex[128];
    while (scan_cb != NULL) {
        if (!pending && scanf("%u %u %127s", &at, &address, hex) != 3) {
            return;
        }
        pending = true;
        if (at >= end_ms) {
            return;
        }
        pending = false;
        uint8_t bytes[64];
        const size_t length = strlen(hex) / 2u;
        for (size_t index = 0; index < length; ++index) {
            unsigned int byte;
            sscanf(hex + 2u * index, "%2x", &byte);
            bytes[index] = (uint8_t)byte;
        }
        const bt_addr_le_t from = {1u, {(uint8_t)address, (uint8_t)(address >> 8),
                                        (uint8_t)(address >> 16), 0, 0, 0xc0u}};
        struct net_buf_simple data = {bytes, (uint16_t)length};
        scan_cb(&from, 0, 0, &data);
    }
}

uint32_t k_uptime_get_32(void) { return now_ms; }

void k_sleep(uint32_t ms)
{
    const uint32_t end = now_ms + ms;
    receive_until(end < run_ms ? end : run_ms);
    now_ms = end;
    if (now_ms >= run_ms) {
        finish();
    }
}

int main(int argc, char **argv)
{
    if (argc != 9) {
        return 2;
    }
    run_ms = (uint32_t)strtoul(argv[1], NULL, 0);
    for (int index = 0; index < 4; ++index) {
        config[index + 1] = (uint32_t)strtoul(argv[4 + index], NULL, 0);
    }
    if (strcmp(argv[3], "-") == 0) {
        if (freopen(argv[2], "r", stdin) == NULL) {
            return 2;
        }
    } else {
        journal_path = argv[2];
        ram_path = argv[8];
        load(journal_path, journal, JOURNAL_SIZE);
        load(ram_path, ram_page, RAM_PAGE_SIZE);
        air = fopen(argv[3], "w");
    }
    machine_main();
    finish();
}
