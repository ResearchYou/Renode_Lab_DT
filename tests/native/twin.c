/*
 * Native twin: runs one power-up of a token firmware as a Linux process, against a C copy of
 * renode/peripherals/MockUSBHIDHost.cs and of Renode's view of the STM32F4 flash (a word can
 * be written without an erase, and a sector that was never erased reads 0).
 *
 *   twin SCRIPT STATE FLASH OUTDIR
 *
 * STATE carries the host's position from one power-up to the next, FLASH is sectors 1 and 2.
 * With TWIN_CUT=n the power fails at the n-th flash operation of the power-up (a word about to
 * be programmed, or an erase, which then leaves the sector half erased), and at the next
 * power-up the host sends the unanswered request again: the session of spike/level4.
 * With TWIN_LEGACY=1 the host behaves as it did up to image yk12: during a hold the next
 * request can already be read and answered.
 *
 * A register access goes through a function that first handles what the previous access left
 * behind, because plain C cannot trap a store.
 */
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/personality.h>
#include <sys/time.h>
#include <unistd.h>

int firmware_main(void);

#define SECTOR_ADDR 0x08004000UL
#define SECTOR_SIZE 0x4000UL
#define SECTORS     2U          /* sector 1, and sector 2 for a firmware that strays there */
#define MAX_ROWS 128

static struct { char label[40]; int touch, cut; uint8_t frame[64]; } rows[MAX_ROWS];
static int row_count, row, out_ready, waiting, holding, done, legacy;
static uint8_t out[64], in[64];
static volatile uint32_t control, keyr, uart_dr = 0xFFFFFFFFU, cr = 0x80000000U, in_slot;
static uint32_t cr_seen = 0x80000000U, in_index = 16;
static int keys, cut_at, flash_ops;
static FILE *host_log, *uart_log, *cr_log;
static const char *state_path;

static void host(const char *event) { fprintf(host_log, "00:00:00.0000 [INFO] mockUsb: MOCK_USB_HOST: %s", event); }

static void hex(const uint8_t *b)
{
    fprintf(host_log, " frame=");
    for (int i = 0; i < 64; i++) fprintf(host_log, "%02X", b[i]);
    fprintf(host_log, "\n");
}

static void finish(int sig)
{
    (void)sig;
    FILE *f = fopen(state_path, "w");
    fprintf(f, "%d %d %d %d\n", row, holding, done, waiting);
    fclose(f);
    fflush(host_log); fflush(uart_log); fflush(cr_log);
    _exit(0);
}

static void end_soon(void)
{
    struct itimerval t = {{0, 0}, {0, 20000}};
    setitimer(ITIMER_VIRTUAL, &t, 0);
}

static void present(void)
{
    memcpy(out, rows[row].frame, 64);
    memset(in, 0, 64);
    out_ready = waiting = 1;
    host("OUT");
    fprintf(host_log, " row=%d label=%s touch=%d", row + 1, rows[row].label, rows[row].touch);
    hex(out);
}

static void take_answer(void)
{
    if (!waiting) {
        host("UNASKED");
        hex(in);
        return;
    }
    host("IN");
    fprintf(host_log, " row=%d label=%s", row + 1, rows[row].label);
    hex(in);
    int cut = rows[row].cut;
    waiting = out_ready = 0;
    memset(out, 0, 64);
    memset(in, 0, 64);
    if (++row >= row_count) {
        done = 1;
        host("SCRIPT_DONE\n");
        end_soon();
    } else if (cut) {
        holding = 1;
        host("HOLD");
        fprintf(host_log, " after=%d\n", row);
        if (legacy) { present(); out_ready = 0; }
        end_soon();
    } else {
        present();
    }
}

static void sync_registers(void)
{
    if (in_index < 16) {
        for (int b = 0; b < 4; b++) in[in_index * 4 + b] = (uint8_t)(in_slot >> (8 * b));
        in_index = 16;
    }
    if (control) {
        uint32_t v = control;
        control = 0;
        if (v & 1U) out_ready = 0;
        if (v & 2U) take_answer();
    }
    if (uart_dr != 0xFFFFFFFFU) {
        fputc((int)(uart_dr & 0xFFU), uart_log);
        uart_dr = 0xFFFFFFFFU;
    }
    if (keyr) {
        keys = (keyr == 0x45670123U) ? 1 : (keyr == 0xCDEF89ABU && keys == 1) ? 2 : 0;
        keyr = 0;
        if (keys == 2) { cr &= ~0x80000000U; cr_seen = cr; }
    }
    if (cr != cr_seen) {
        fprintf(cr_log, "16 %u\n", cr);
        if (cr_seen & 0x80000000U) cr = cr_seen;          /* locked: the write is ignored */
        uint32_t sector = ((cr >> 3) & 0xFU) - 1U;
        int programs = (cr & 3U) == 1U, erases = (cr & 0x10002U) == 0x10002U;
        if ((programs || erases) && ++flash_ops == cut_at) {
            if (erases && sector < SECTORS)
                memset((void *)(SECTOR_ADDR + sector * SECTOR_SIZE), 0xFF, SECTOR_SIZE / 2);
            finish(0);
        }
        if (erases && sector < SECTORS)
            memset((void *)(SECTOR_ADDR + sector * SECTOR_SIZE), 0xFF, SECTOR_SIZE);
        cr &= ~0x10000U;
        cr_seen = cr;
    }
}

uint32_t twin_mock_status(void)
{
    sync_registers();
    return (out_ready ? 1U : 0U) | (waiting && rows[row].touch ? 4U : 0U) | (done ? 8U : 0U);
}
uint32_t twin_out_word(uint32_t i) { uint32_t w; sync_registers(); memcpy(&w, out + 4 * (i & 15U), 4); return w; }
volatile uint32_t *twin_in_word(uint32_t i) { sync_registers(); in_index = i & 15U; return &in_slot; }
volatile uint32_t *twin_mock_control(void) { sync_registers(); return &control; }
volatile uint32_t *twin_uart_dr(void) { sync_registers(); return &uart_dr; }
volatile uint32_t *twin_flash_keyr(void) { sync_registers(); return &keyr; }
volatile uint32_t *twin_flash_cr(void) { sync_registers(); return &cr; }
uint32_t twin_flash_sr(void) { sync_registers(); return 0; }

static FILE *append(const char *dir, const char *name)
{
    char path[4096];
    snprintf(path, sizeof path, "%s/%s", dir, name);
    FILE *f = fopen(path, "a");
    if (!f) { perror(path); exit(2); }
    return f;
}

static void map(unsigned long addr, unsigned long size, int fd)
{
    int flags = MAP_FIXED_NOREPLACE | (fd < 0 ? MAP_PRIVATE | MAP_ANONYMOUS : MAP_SHARED);
    if (mmap((void *)addr, size, PROT_READ | PROT_WRITE, flags, fd, 0) != (void *)addr) {
        perror("mmap");
        exit(2);
    }
}

int main(int argc, char **argv)
{
    if (argc != 5) return 2;
    /* A randomised heap can land on the flash addresses (seen once in some thousand runs). */
    int persona = personality(0xFFFFFFFF);
    if (!(persona & ADDR_NO_RANDOMIZE) && personality(persona | ADDR_NO_RANDOMIZE) != -1)
        execv("/proc/self/exe", argv);
    legacy = getenv("TWIN_LEGACY") != 0;
    cut_at = getenv("TWIN_CUT") ? atoi(getenv("TWIN_CUT")) : 0;
    state_path = argv[2];
    host_log = append(argv[4], "renode.log");
    uart_log = append(argv[4], "token_uart.txt");
    cr_log = append(argv[4], "flash_cr.log");

    FILE *script = fopen(argv[1], "r");
    char frame[200];
    while (script && row_count < MAX_ROWS && fscanf(script, "%39s %d %d %199s", rows[row_count].label,
                     &rows[row_count].touch, &rows[row_count].cut, frame) == 4) {
        for (int i = 0; i < 64; i++) {
            unsigned v;
            sscanf(frame + 2 * i, "%2x", &v);
            rows[row_count].frame[i] = (uint8_t)v;
        }
        row_count++;
    }

    map(SECTOR_ADDR, SECTORS * SECTOR_SIZE, open(argv[3], O_RDWR));
    map(0x40010000UL, 0x20000UL, -1);     /* USART, GPIO, RCC: plain storage */

    signal(SIGVTALRM, finish);
    signal(SIGSEGV, finish);
    FILE *state = fopen(state_path, "r");
    if (!state) {
        host("SCRIPT");
        fprintf(host_log, " rows=%d\n", row_count);
        present();
    } else {
        int was_waiting;
        if (fscanf(state, "%d %d %d %d", &row, &holding, &done, &was_waiting) != 4) return 2;
        fclose(state);
        if (holding) {
            holding = 0;
            host("RESUME");
            fprintf(host_log, " row=%d label=%s\n", row + 1, row < row_count ? rows[row].label : "-");
            if (row < row_count) present();
        } else if (!done && getenv("TWIN_CUT")) {
            present();
        } else if (!done) {
            host("LATE");
            fprintf(host_log, " row=%d label=%s\n", row + 1, rows[row].label);
        }
    }
    struct itimerval limit = {{0, 0}, {1, 0}};
    setitimer(ITIMER_VIRTUAL, &limit, 0);
    firmware_main();
    for (;;) { }
}
