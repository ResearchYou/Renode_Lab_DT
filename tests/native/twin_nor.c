/*
 * Native twin of level 4: a token firmware as a Linux process against a C copy of
 * harness/renode/peripherals/PowerCutBench.cs (host, power supply, NOR flash). It writes the same log.
 *
 *   twin SCRIPT LOG UART [TRACE]
 *
 * Every power-up is a child process; host and flash live in shared memory. TRACE gets every
 * register write and flash store, so a test can replay the session on the C# classes.
 *
 * Plain C cannot trap a store. Each register access first handles what was stored since the
 * last one; a store to flash is found by comparing the sectors with a copy.
 */
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/personality.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <unistd.h>

int firmware_main(void);

#define SECTOR_ADDR 0x08004000UL
#define SECTOR_SIZE 0x4000U
#define TORN_ERASE 1024U    /* bytes that an interrupted erase leaves blank */
#define MAX_ROWS 256
#define MAX_CUTS 16
#define MAX_LINES 100
#define LOCK 0x80000000U
#define START 0x10000U

struct cut { char kind[8]; int count; char tag[24]; };
static struct { int touch, cuts; struct cut cut[4]; uint8_t frame[64]; } rows[MAX_ROWS];
static int row_count;

static struct shared {
    int index, out_ready, waiting, done, lines, power_off;
    int armed, left, queued;
    struct cut queue[MAX_CUTS * 4];
    uint8_t out[64], in[64], data[2 * SECTOR_SIZE];
} *s;
static uint8_t *const flash = (uint8_t *)SECTOR_ADDR;
static FILE *bench_log, *uart_log, *trace;

static volatile uint32_t control, keyr, uart_dr = 0xFFFFFFFFU, cr = LOCK, in_slot;
static uint32_t cr_seen = LOCK, in_index = 16;
static int first_key, programming;

static void base64(FILE *f, const uint8_t *p, size_t n)
{
    static const char set[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    for (size_t i = 0; i < n; i += 3) {
        uint32_t v = (uint32_t)p[i] << 16 | (i + 1 < n ? p[i + 1] << 8 : 0) | (i + 2 < n ? p[i + 2] : 0);
        fputc(set[v >> 18], f);
        fputc(set[v >> 12 & 63], f);
        fputc(i + 1 < n ? set[v >> 6 & 63] : '=', f);
        fputc(i + 2 < n ? set[v & 63] : '=', f);
    }
}

static void line(const char *text, const uint8_t *frame, int dump)
{
    fputs(text, bench_log);
    for (int i = 0; frame && i < 64; i++) fprintf(bench_log, "%02X", frame[i]);
    if (dump) base64(bench_log, s->data, sizeof s->data);
    fputs(" t=0\n", bench_log);
}

static void end(void)
{
    fflush(bench_log); fflush(uart_log);
    if (trace) fflush(trace);
    _exit(0);
}
static void out_of_time(int sig) { (void)sig; end(); }

static void arm(void)
{
    if (!s->armed && s->queued) { s->armed = 1; s->left = s->queue[0].count; }
}

static int operation(int erase)
{
    if (!s->armed) return 0;
    if (!strcmp(s->queue[0].kind, "erase")) return erase;
    if (!strcmp(s->queue[0].kind, "word") && erase) return 0;
    return --s->left == 0;
}

static void cut_power(void)
{
    char text[80];
    snprintf(text, sizeof text, "CUT tag=%s row=%d flash=", s->queue[0].tag, s->index + 1);
    line(text, 0, 1);
    s->armed = 0;
    memmove(s->queue, s->queue + 1, sizeof(struct cut) * (size_t)--s->queued);
    s->power_off = 1;
    end();
}

static void present(void)
{
    char text[40];
    memcpy(s->out, rows[s->index].frame, 64);
    memset(s->in, 0, 64);
    s->out_ready = s->waiting = 1;
    snprintf(text, sizeof text, "OUT row=%d frame=", s->index + 1);
    line(text, s->out, 0);
}

static void take_answer(void)
{
    char text[40];
    snprintf(text, sizeof text, "IN row=%d frame=", s->index + 1);
    line(text, s->in, 0);
    s->waiting = s->out_ready = 0;
    if (++s->index < row_count) {
        int cuts = rows[s->index].cuts;
        if (s->armed && cuts && !strcmp(s->queue[0].kind, "erase") && strcmp(rows[s->index].cut[0].kind, "erase")) {
            memmove(s->queue + cuts, s->queue, sizeof(struct cut) * (size_t)s->queued);
            memcpy(s->queue, rows[s->index].cut, sizeof(struct cut) * (size_t)cuts);
            s->queued += cuts;
            s->armed = 0;
        } else {
            for (int i = 0; i < cuts; i++) s->queue[s->queued++] = rows[s->index].cut[i];
        }
        arm();
        present();
        return;
    }
    s->done = 1;
    line("DONE flash=", 0, 1);
    struct itimerval t = {{0, 0}, {0, 20000}};
    setitimer(ITIMER_VIRTUAL, &t, 0);
}

static void violation(const char *kind, unsigned where)
{
    char text[60];
    if (s->lines++ >= MAX_LINES) return;
    snprintf(text, sizeof text, "VIOLATION kind=%s offset=%u", kind, where);
    line(text, 0, 0);
}

static void erase_sector(unsigned sector)
{
    int torn = operation(1);
    if (s->lines++ < MAX_LINES) {
        char text[60];
        snprintf(text, sizeof text, "ERASE sector=%u cut=%d before=", sector, torn);
        line(text, 0, 1);
    }
    for (unsigned i = 0; i < SECTOR_SIZE; i++)
        s->data[(sector - 1) * SECTOR_SIZE + i] |= torn && i >= TORN_ERASE && i % 4 > 1 ? 0 : 0xFF;
    memcpy(flash, s->data, sizeof s->data);
    if (torn) cut_power();
}

static void flash_stores(void)
{
    if (!memcmp(flash, s->data, sizeof s->data)) return;
    for (unsigned at = 0; at < sizeof s->data; at += 4) {
        uint32_t value, old;
        memcpy(&value, flash + at, 4);
        memcpy(&old, s->data + at, 4);
        if (value == old) continue;
        if (trace) fprintf(trace, "W %lu %u\n", SECTOR_ADDR + at, value);
        if (!programming) {
            violation("no_pg", at);
        } else {
            if (old != 0xFFFFFFFFU) violation("not_erased", at);
            int torn = operation(0);
            old &= torn ? value | 0xFFFF0000U : value;
            memcpy(s->data + at, &old, 4);
            if (torn) cut_power();
        }
        memcpy(flash + at, s->data + at, 4);
    }
}

static void take_register_write(void)
{
    if (in_index < 16) {
        if (trace) fprintf(trace, "W %u %u\n", 0x50000200U + in_index * 4U, in_slot);
        memcpy(s->in + in_index * 4, (const void *)&in_slot, 4);
        in_index = 16;
    }
    if (control) {
        uint32_t v = control;
        control = 0;
        if (trace) fprintf(trace, "W %u %u\n", 0x50000004U, v);
        if (v & 1U) s->out_ready = 0;
        if ((v & 2U) && s->waiting) take_answer();
    }
    if (uart_dr != 0xFFFFFFFFU) {
        fputc((int)(uart_dr & 0xFFU), uart_log);
        uart_dr = 0xFFFFFFFFU;
    }
    if (keyr) {
        if (trace) fprintf(trace, "W %u %u\n", 0x40023C04U, keyr);
        if (first_key && keyr == 0xCDEF89ABU) { cr &= ~LOCK; cr_seen = cr; }
        first_key = keyr == 0x45670123U;
        keyr = 0;
    }
    if (cr != cr_seen) {
        uint32_t value = cr;
        if (trace) fprintf(trace, "W %u %u\n", 0x40023C10U, value);
        cr = cr_seen;
        if (cr_seen & LOCK) return;
        cr = cr_seen = value & ~START;
        programming = (value & (LOCK | 7U)) == 1U;
        if (value & START) {
            unsigned sector = value >> 3 & 0xFU;
            if ((value & 6U) == 2U && (sector == 1U || sector == 2U)) erase_sector(sector);
            else violation("erase_elsewhere", sector);
        }
    }
}

/* Between two calls there is at most one register write, and stores to flash come after it. */
static void sync_registers(void)
{
    take_register_write();
    flash_stores();
}

uint32_t twin_mock_status(void)
{
    sync_registers();
    return (s->out_ready ? 1U : 0U) | (s->waiting && rows[s->index].touch ? 4U : 0U) | (s->done ? 8U : 0U);
}
uint32_t twin_out_word(uint32_t i) { uint32_t w; sync_registers(); memcpy(&w, s->out + 4 * (i & 15U), 4); return w; }
volatile uint32_t *twin_in_word(uint32_t i) { sync_registers(); in_index = i & 15U; return &in_slot; }
volatile uint32_t *twin_mock_control(void) { sync_registers(); return &control; }
volatile uint32_t *twin_uart_dr(void) { sync_registers(); return &uart_dr; }
volatile uint32_t *twin_flash_keyr(void) { sync_registers(); return &keyr; }
volatile uint32_t *twin_flash_cr(void) { sync_registers(); return &cr; }
uint32_t twin_flash_sr(void) { sync_registers(); return 0; }

static void map(unsigned long addr, unsigned long size)
{
    if (mmap((void *)addr, size, PROT_READ | PROT_WRITE,
             MAP_FIXED_NOREPLACE | MAP_PRIVATE | MAP_ANONYMOUS, -1, 0) != (void *)addr) {
        perror("mmap");
        exit(2);
    }
}

static void read_script(const char *path)
{
    FILE *f = fopen(path, "r");
    char cuts[200], frame[200];
    int touch;
    while (f && row_count < MAX_ROWS && fscanf(f, "%*s %d %199s %199s", &touch, cuts, frame) == 3) {
        rows[row_count].touch = touch;
        for (char *c = strtok(cuts, ","); c && *c != '-'; c = strtok(0, ",")) {
            struct cut *to = &rows[row_count].cut[rows[row_count].cuts++];
            sscanf(c, "%7[^:]:%d:%23s", to->kind, &to->count, to->tag);
        }
        for (int i = 0; i < 64; i++) {
            unsigned v;
            sscanf(frame + 2 * i, "%2x", &v);
            rows[row_count].frame[i] = (uint8_t)v;
        }
        row_count++;
    }
}

int main(int argc, char **argv)
{
    if (argc < 4) return 2;
    /* A randomised heap can land on the flash addresses. */
    int persona = personality(0xFFFFFFFF);
    if (!(persona & ADDR_NO_RANDOMIZE) && personality(persona | ADDR_NO_RANDOMIZE) != -1)
        execv("/proc/self/exe", argv);
    read_script(argv[1]);
    s = mmap(0, sizeof *s, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    bench_log = fopen(argv[2], "w");
    uart_log = fopen(argv[3], "w");
    trace = argc > 4 ? fopen(argv[4], "w") : 0;
    map(SECTOR_ADDR, sizeof s->data);
    map(0x40010000UL, 0x20000UL);     /* USART, GPIO, RCC: plain storage */
    fprintf(bench_log, "SCRIPT rows=%d t=0\n", row_count);
    present();
    for (;;) {
        fflush(bench_log); fflush(uart_log);
        if (trace) fflush(trace);
        pid_t child = fork();
        if (child == 0) {
            memcpy(flash, s->data, sizeof s->data);
            signal(SIGVTALRM, out_of_time);
            signal(SIGSEGV, out_of_time);
            struct itimerval limit = {{0, 0}, {1, 0}};
            setitimer(ITIMER_VIRTUAL, &limit, 0);
            firmware_main();
            for (;;) { }
        }
        waitpid(child, 0, 0);
        if (!s->power_off) return 0;
        s->power_off = 0;
        fseek(bench_log, 0, SEEK_END);
        line("POWER_ON late=0", 0, 0);
        if (trace) { fseek(trace, 0, SEEK_END); fputs("X\n", trace); }
        arm();
        if (!s->done) present();
    }
}
