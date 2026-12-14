/*
 * Scripted test PLC for the trusted field node smoke run. Test only, never shipped.
 *
 * Polls the units on the spec's schedule, switches the plant into the situations the timing
 * and fault checks need and logs one `M t= ...` line per request and reply. The loop wakes
 * every 100 us so a request leaves at its intended time and a reply is noticed quickly.
 */

#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>

#include "mb_crc.h"

#define MS(ms) ((uint64_t)(ms) * 1000u)
#define SEC(sec) ((uint64_t)(sec) * 1000u * 1000u)

/* The poll loop wakes every 100 us so a reply is noticed quickly. It does not sleep on that
 * timer all day: at the end of a wait only the remaining tick time is slept. The 2 kHz tick
 * (prj.conf) rounds every sleep up to 500 us, so every gap below is such a multiple. */
#define TICK_US 100u
#define QUIET_UNTIL_US 0u
#define REPLY_GAP_US MS(50)
#define REPLY_SILENCE_US 2005u /* 3.5 characters after the last reply byte */
#define RETRY_DELAY_US MS(60)
#define FIFO_GAP_US 500u /* the hardware FIFO holds 8 bytes; let it drain between frames */

#define FRAME_MAX 32u /* the longest frame here: the 19-byte FC 0x10 of hmi_mirror */
#define UNIT_HMI 5u
#define BROADCAST 0u
#define FC_READ_INPUT 0x04u
#define FC_WRITE_COIL 0x05u
#define FC_WRITE_HOLDING 0x06u
#define FC_WRITE_MULTIPLE 0x10u
#define FC_EXCEPTION 0x80u
#define COIL_ON 0xFF00u
#define COIL_OFF 0x0000u
#define EXC_ILLEGAL_VALUE 0x03u
#define EXC_BUSY 0x06u
#define CR_HEARTBEAT 0x0002u
#define MIRROR_REGS 4u /* holding 0x0003..0x0006 after the heartbeat at 0x0002 */
#define HMI_SPEED 70u
#define HMI_SPEED_HIGH 150u
#define DOSE_SAFE 190u
#define DOSE_PEAK 260u
#define SPEED_REOPEN 60u
#define RETRIES_PEAK 2u
#define RETRIES_KNOWN 3u
#define GAP_NORMAL_US MS(50)
/* From the unserved unit-9 read to the n3 poll: over T1.5 (860 us, a gap inside a frame) and
 * under T3.5 (2005 us, a frame of its own), so the bus sees one broken frame. A busy wait, once:
 * a sleep is rounded to the 2 kHz tick, and k_usleep(1000) + frame_gap() left 2000 us, two
 * whole frames (review smoke cz-aql5d-smoke1, 21.04 s). */
#define GAP_TIGHT_US 1200u
#define UNIT_NOBODY 9u /* no node serves it, so a request to it gets no reply */
/* A stall after the third byte of the n3 read, over T1.5: a gap inside one frame. */
#define SPLIT_STALL_US 1000u
#define STALL_AFTER 3u

enum send_mode {
    SEND_NORMAL,
    SEND_TIGHT, /* no frame_gap(): the caller timed the gap before it */
    SEND_SPLIT, /* 1 ms stall after the third byte: GAP_SPLIT */
    SEND_BCAST, /* unit 0, nobody replies */
};

static const struct device *const bus_uart = DEVICE_DT_GET(DT_NODELABEL(usart3));

static bool reply_active;
static bool reply_seen;
static uint64_t reply_first_us;
static uint64_t reply_deadline;
static uint8_t reply_buf[FRAME_MAX];
static size_t reply_len;
static uint64_t reply_end;
static bool reply_exception;

static uint64_t now_us(void)
{
    return k_uptime_get() * 1000u + k_cyc_to_us_floor64(k_cycle_get_64() % k_ticks_to_cyc_floor32(1));
}

/* Collects the reply bytes; collect() decides whether it is an exception. */
static void reply_isr(const struct device *dev, void *user_data)
{
    ARG_UNUSED(user_data);

    while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
        uint8_t scratch[32];
        int got = uart_fifo_read(dev, scratch, sizeof(scratch));

        if (got <= 0) {
            return;
        }
        if (!reply_seen) {
            reply_first_us = now_us();
            reply_len = 0u;
        }
        /* Kept only for the log; an over-long reply is cut. */
        for (int i = 0; i < got && reply_len < FRAME_MAX; i++) {
            reply_buf[reply_len++] = scratch[i];
        }
        reply_seen = true;
        reply_active = true;
        reply_deadline = now_us() + REPLY_SILENCE_US;
    }
}

static size_t frame(uint8_t *f, uint8_t unit, uint8_t fc, uint16_t addr, uint16_t value)
{
    f[0] = unit;
    f[1] = fc;
    f[2] = (uint8_t)(addr >> 8);
    f[3] = (uint8_t)addr;
    f[4] = (uint8_t)(value >> 8);
    f[5] = (uint8_t)value;
    return 6u; /* CRC appended by send() */
}

/* One `M t=` log line, formatted whole before it is printed: printk takes a path through the
 * console that can let a queued line's tail arrive after the next one starts. */
static void log_at(uint64_t at, const char *fmt, ...)
{
    char line[96];
    va_list args;

    int n = snprintf(line, sizeof(line), "M t=%llu ", (unsigned long long)at);

    va_start(args, fmt);
    vsnprintf(line + n, sizeof(line) - (size_t)n, fmt, args);
    va_end(args);
    printk("%s", line);
}

static void log_line(const char *fmt, ...)
{
    char line[96];
    va_list args;

    int n = snprintf(line, sizeof(line), "M t=%llu ", (unsigned long long)now_us());

    va_start(args, fmt);
    vsnprintf(line + n, sizeof(line) - (size_t)n, fmt, args);
    va_end(args);
    printk("%s", line);
}

static void log_hex(uint64_t at, const char *tag, const uint8_t *f, size_t len, unsigned extra)
{
    char hex[2 * FRAME_MAX + 1];

    for (size_t i = 0; i < len; i++) {
        snprintf(&hex[2 * i], 3, "%02x", f[i]);
    }
    log_at(at, "%s len=%u exc=%u hex=%s\n", tag, (unsigned)len, extra, hex);
}

/* The device sends the bytes back to back; the short sleeps around a request keep its own UART
 * work from overlapping a frame. */
static void frame_gap(void)
{
    k_usleep(FIFO_GAP_US);
}

/* Writes the frame out with its CRC and logs it. */
static bool send_ready(uint8_t *f, size_t len, enum send_mode mode)
{
    reply_active = false;
    reply_seen = false;
    reply_end = 0u;
    reply_exception = false;
    reply_first_us = 0u;
    if (mode != SEND_TIGHT) {
        frame_gap();
    }
    /* logged before the write, so its stamp is that of the first byte */
    log_hex(now_us(), "SEND", f, len, 0u);
    for (size_t i = 0; i < len; i++) {
        uart_poll_out(bus_uart, f[i]);
        if (mode == SEND_SPLIT && i + 1u == STALL_AFTER) {
            k_busy_wait(SPLIT_STALL_US);
        }
    }
    return true;
}

/* Writes out a request whose CRC is not there yet. The device sends the bytes back to back,
 * as a real UART does; sleeping between them would add gaps inside the frame. */
static bool send(uint8_t *f, size_t len, enum send_mode mode)
{
    uint16_t crc = mb_crc16(f, len);

    f[len] = (uint8_t)(crc & 0xFFu);
    f[len + 1u] = (uint8_t)(crc >> 8);
    return send_ready(f, len + 2u, mode);
}

/* Waits for the reply and its closing silence. False on timeout. */
static bool collect(void)
{
    uint64_t first_byte_max = now_us() + REPLY_GAP_US;

    while (!reply_seen && now_us() < first_byte_max) {
        k_usleep(TICK_US);
    }
    if (!reply_seen) {
        log_line("TIMEOUT\n");
        reply_end = now_us();
        return false;
    }
    while (now_us() < reply_deadline) {
        reply_active = false;
        k_usleep(TICK_US);
    }
    reply_end = now_us();
    /* An exception reply carries fc | 0x80 in byte 1 (byte 0 is the unit). The first read
     * can hold a single byte, so this is decided on the whole reply (aql5c-mfix: the F3 busy
     * reply 02 86 06 was taken for a normal one and never retried). */
    reply_exception = reply_len >= 2u && (reply_buf[1] & FC_EXCEPTION) != 0u;
    log_hex(reply_first_us, "REPLY", reply_buf, reply_len, reply_exception ? 1u : 0u);
    return true;
}

/* Sleeps in TICK_US steps, so the device's UART work gets the CPU in between. */
static void wait_until(uint64_t due)
{
    for (;;) {
        uint64_t now = now_us();

        if (now >= due) {
            return;
        }
        k_sleep(now + TICK_US < due ? K_USEC(TICK_US) : K_TIMEOUT_ABS_US(due));
    }
}

/* Next request may start at least 3.5 characters after the previous reply. */
static uint64_t after_reply(uint64_t gap_us)
{
    uint64_t base = reply_end != 0u ? reply_end : now_us();

    return base + gap_us;
}

static void wait_gap(uint64_t due)
{
    wait_until(due);
}

/* An event's due time while it is still ahead, UINT64_MAX once it has run. */
static uint64_t due_of(uint64_t at, bool done)
{
    return done ? UINT64_MAX : at;
}

static void poll(uint8_t unit, uint16_t count)
{
    uint8_t f[FRAME_MAX];
    size_t n = frame(f, unit, FC_READ_INPUT, 0u, count);

    if (send(f, n, SEND_NORMAL)) {
        collect();
    }
}

static void write_coil(uint8_t unit, bool on, bool expect_exception)
{
    uint8_t f[FRAME_MAX];
    size_t n = frame(f, unit, FC_WRITE_COIL, 0u, on ? COIL_ON : COIL_OFF);

    if (send(f, n, SEND_NORMAL) && collect() && expect_exception && !reply_exception) {
        log_line("NO_EXC\n");
    }
}

/* A holding write with retries after a busy reply. */
static void write_reg(uint8_t unit, uint16_t value, uint16_t retries, bool expect_exception)
{
    uint8_t f[FRAME_MAX];
    size_t n = frame(f, unit, FC_WRITE_HOLDING, 0u, value);

    for (uint16_t attempt = 0u; attempt <= retries; attempt++) {
        bool got = send(f, n, SEND_NORMAL) && collect();

        if (!got || !reply_exception || attempt == retries) {
            if (expect_exception && !reply_exception) {
                log_line("NO_EXC\n");
            }
            return;
        }
        wait_until(after_reply(RETRY_DELAY_US));
    }
}

/* One FC 0x10 per second: the heartbeat (0x0002) and the four mirror registers (0x0003..0x0006),
 * five registers, 10 data bytes, 19 bytes with the CRC. */
static void hmi_mirror(uint16_t heartbeat)
{
    uint8_t f[FRAME_MAX];
    static const uint16_t mirror[MIRROR_REGS] = {0u, 0u, 0u, 0u, 0u};

    f[0] = UNIT_HMI;
    f[1] = FC_WRITE_MULTIPLE;
    f[2] = 0u;
    f[3] = (uint8_t)CR_HEARTBEAT;
    f[4] = 0u;
    f[5] = 1u + MIRROR_REGS;
    f[6] = (uint8_t)(2u * (1u + MIRROR_REGS));
    f[7] = (uint8_t)(heartbeat >> 8);
    f[8] = (uint8_t)heartbeat;
    for (uint16_t i = 0u; i < MIRROR_REGS; i++) {
        f[9u + 2u * i] = (uint8_t)(mirror[i] >> 8);
        f[10u + 2u * i] = (uint8_t)mirror[i];
    }
    const size_t body = 9u + 2u * MIRROR_REGS;
    uint16_t crc = mb_crc16(f, body);

    f[body] = (uint8_t)(crc & 0xFFu);
    f[body + 1u] = (uint8_t)(crc >> 8);
    if (send_ready(f, body + 2u, SEND_NORMAL)) {
        collect();
    }
}

int main(void)
{
    uint16_t heartbeat = 0u;
    uint64_t boot;

    if (!device_is_ready(bus_uart)) {
        printk("M BOOT_ERROR\n");
        return 0;
    }
    uart_irq_callback_user_data_set(bus_uart, reply_isr, NULL);
    uart_irq_rx_enable(bus_uart);
    boot = now_us();
    log_line("BOOT\n");

    /* Scripted events, picked in time order between the periodic polls. */
    const uint64_t events[] = {
        boot + SEC(6), boot + SEC(9), boot + SEC(14) + MS(100), boot + SEC(18) + MS(500),
        boot + SEC(20), boot + SEC(21), boot + SEC(22), boot + SEC(23), boot + SEC(26),
    };
    const size_t event_count = sizeof(events) / sizeof(events[0]);
    bool ran[event_count];
    uint64_t next_200 = boot, next_500 = boot, next_1000 = boot;

    for (size_t i = 0; i < event_count; i++) {
        ran[i] = false;
    }
    /* The periodic timeline starts at boot, after the scripted events at 6 s and later. */
    next_200 = boot + MS(100);

    while (true) {
        uint64_t due_event = UINT64_MAX;
        size_t which = event_count;

        for (size_t i = 0; i < event_count; i++) {
            uint64_t due = due_of(events[i], ran[i]);

            if (due < due_event) {
                due_event = due;
                which = i;
            }
        }
        /* the 200 ms tick comes first, then 500 ms, then 1 s, so a due one is never starved */
        uint64_t due_period = next_200 <= next_500 ? next_200 : next_500;

        due_period = due_period <= next_1000 ? due_period : next_1000;
        /* Nothing goes out before its time. Without this wait the loop ran the polls back to
         * back (units 3 and 4 about 1.7 times their rate) and every scripted event fired early:
         * the unit-2 writes ended before F3 opened at 14 s (run aql5c-base). */
        wait_until(due_event <= due_period ? due_event : due_period);
        if (due_event <= due_period) {
            ran[which] = true;
            switch (which) {
            case 0:
                wait_until(after_reply(GAP_NORMAL_US));
                write_reg(1u, HMI_SPEED, 0u, false);
                wait_until(after_reply(GAP_NORMAL_US));
                write_coil(1u, true, false);
                break;
            case 1:
                wait_until(after_reply(GAP_NORMAL_US));
                write_coil(2u, true, false);
                wait_until(after_reply(GAP_NORMAL_US));
                write_reg(2u, DOSE_SAFE, 0u, false);
                break;
            case 2:
                wait_until(after_reply(GAP_NORMAL_US));
                write_reg(2u, DOSE_PEAK, RETRIES_PEAK, false);
                break;
            case 3:
                wait_until(after_reply(GAP_NORMAL_US));
                write_coil(3u, false, false);
                break;
            case 4:
                wait_until(after_reply(GAP_NORMAL_US));
                write_reg(1u, HMI_SPEED_HIGH, RETRIES_KNOWN, true);
                break;
            case 5: {
                /* A request started under T3.5 after a frame merges into it: the bus sees one
                 * broken frame, which n5's monitor logs as st=SPLIT. Nothing serves unit 9, and
                 * the n3 poll that follows GAP_TIGHT_US later is lost in the broken frame, so
                 * the master logs a TIMEOUT for it. */
                uint8_t f[FRAME_MAX];
                size_t n = frame(f, UNIT_NOBODY, FC_READ_INPUT, 0u, 1u);

                wait_until(after_reply(GAP_NORMAL_US));
                send(f, n, SEND_NORMAL);
                k_busy_wait(GAP_TIGHT_US);
                n = frame(f, 3u, FC_READ_INPUT, 0u, 1u);
                if (send(f, n, SEND_TIGHT)) {
                    collect();
                }
                break;
            }
            case 6: {
                uint8_t f[FRAME_MAX];
                size_t n = frame(f, 3u, FC_READ_INPUT, 0u, 1u);

                wait_until(after_reply(GAP_NORMAL_US));
                if (send(f, n, SEND_SPLIT)) {
                    collect();
                }
                break;
            }
            case 7: {
                uint8_t f[FRAME_MAX];
                size_t n = frame(f, BROADCAST, FC_WRITE_HOLDING, 0u, SPEED_REOPEN);

                wait_until(after_reply(GAP_NORMAL_US));
                send(f, n, SEND_BCAST);
                /* No unit answers a broadcast, so collect() never marks its end: without this
                 * the next request followed it 200 us later, below T3.5, and the nodes heard
                 * one 16-byte frame with a bad CRC (aql5c-base, 14.13 s). */
                reply_end = now_us();
                wait_until(after_reply(GAP_NORMAL_US));
                break;
            }
            default:
                wait_until(after_reply(GAP_NORMAL_US));
                write_coil(3u, true, false);
                break;
            }
        } else if (due_period == next_200) {
            next_200 += MS(200);
            poll(4u, 4u);
            wait_until(after_reply(GAP_NORMAL_US));
            poll(3u, 2u);
        } else if (due_period == next_500) {
            next_500 += MS(500);
            poll(1u, 3u);
        } else if (due_period == next_1000) {
            next_1000 += SEC(1);
            poll(2u, 2u);
            wait_until(after_reply(GAP_NORMAL_US));
            hmi_mirror(heartbeat);
            heartbeat++;
        } else {
            frame_gap();
        }
    }
}
