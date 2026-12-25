/* Host unit tests for the trusted Modbus library and the plant model.
 *
 * usage: ./test_main [name-substring]
 * Prints PASS name / FAIL name: why (with the values involved) and exits 1 if any test fails.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../common/mb_crc.h"
#include "../common/mb_frame.h"
#include "../common/mb_slave.h"
#include "../common/plant_model.h"

static int failures;
static const char *current;

#define FAIL_AT(...)                                    \
    do {                                                \
        printf("FAIL %s (line %d): ", current, __LINE__); \
        printf(__VA_ARGS__);                            \
        printf("\n");                                   \
        failures++;                                     \
        return;                                         \
    } while (0)

#define CHECK(cond)                       \
    do {                                  \
        if (!(cond)) {                    \
            FAIL_AT("%s", #cond);         \
        }                                 \
    } while (0)

#define CHECK_EQ(actual, expect)                                                                   \
    do {                                                                                           \
        long long a_ = (long long)(actual), e_ = (long long)(expect);                              \
        if (a_ != e_) {                                                                            \
            FAIL_AT("%s = %lld (0x%llx), expected %lld (0x%llx)", #actual, a_, (unsigned long long)a_, \
                    e_, (unsigned long long)e_);                                                   \
        }                                                                                          \
    } while (0)

#define CHECK_NEAR(actual, expect, tol)                                          \
    do {                                                                         \
        double a_ = (actual), e_ = (expect);                                     \
        if (!(a_ - e_ <= (tol) && e_ - a_ <= (tol))) {                           \
            FAIL_AT("%s = %.6f, expected %.6f +- %g", #actual, a_, e_, (double)(tol)); \
        }                                                                        \
    } while (0)

#define PASS() printf("PASS %s\n", current)

/* ---- request builders ---------------------------------------------------------------- */

static uint8_t req[300];
static size_t req_n;

static size_t with_crc(size_t n)
{
    uint16_t crc = mb_crc16(req, n);
    req[n] = (uint8_t)(crc & 0xFFu);
    req[n + 1] = (uint8_t)(crc >> 8);
    req_n = n + 2;
    return req_n;
}

static size_t build(uint8_t unit, uint8_t fc, uint16_t a, uint16_t b)
{
    req[0] = unit;
    req[1] = fc;
    req[2] = (uint8_t)(a >> 8);
    req[3] = (uint8_t)a;
    req[4] = (uint8_t)(b >> 8);
    req[5] = (uint8_t)b;
    return with_crc(6);
}

static size_t build_multi(uint8_t unit, uint16_t start, uint16_t qty, uint8_t byte_count, const uint16_t *vals)
{
    req[0] = unit;
    req[1] = 0x10;
    req[2] = (uint8_t)(start >> 8);
    req[3] = (uint8_t)start;
    req[4] = (uint8_t)(qty >> 8);
    req[5] = (uint8_t)qty;
    req[6] = byte_count;
    for (size_t i = 0; i < byte_count / 2u; i++) {
        req[7 + 2 * i] = (uint8_t)(vals[i] >> 8);
        req[8 + 2 * i] = (uint8_t)vals[i];
    }
    return with_crc(7u + byte_count);
}

static bool crc_valid(const uint8_t *f, size_t n)
{
    uint16_t crc = mb_crc16(f, n - 2);
    return n >= 4 && f[n - 2] == (uint8_t)(crc & 0xFFu) && f[n - 1] == (uint8_t)(crc >> 8);
}

/* ---- register tables behind the callbacks -------------------------------------------- */

#define TABLE 256u
static struct {
    bool coils[TABLE];
    uint16_t holding[TABLE], input[TABLE];
    uint16_t fail_addr; /* a callback touching this address returns DEVICE_FAILURE */
    unsigned calls;
} rs;

static enum mb_exc cb_check(uint16_t addr)
{
    rs.calls++;
    if (addr == rs.fail_addr) {
        return MB_EX_DEVICE_FAILURE;
    }
    return addr < TABLE ? MB_EX_NONE : MB_EX_ILLEGAL_ADDRESS;
}
static enum mb_exc rd_coil(void *c, uint16_t a, bool *v)
{
    (void)c;
    enum mb_exc e = cb_check(a);
    if (e == MB_EX_NONE) {
        *v = rs.coils[a];
    }
    return e;
}
static enum mb_exc rd_hold(void *c, uint16_t a, uint16_t *v)
{
    (void)c;
    enum mb_exc e = cb_check(a);
    if (e == MB_EX_NONE) {
        *v = rs.holding[a];
    }
    return e;
}
static enum mb_exc rd_in(void *c, uint16_t a, uint16_t *v)
{
    (void)c;
    enum mb_exc e = cb_check(a);
    if (e == MB_EX_NONE) {
        *v = rs.input[a];
    }
    return e;
}
static enum mb_exc wr_coil(void *c, uint16_t a, bool v)
{
    (void)c;
    enum mb_exc e = cb_check(a);
    if (e == MB_EX_NONE) {
        rs.coils[a] = v;
    }
    return e;
}
static enum mb_exc wr_hold(void *c, uint16_t a, uint16_t v)
{
    (void)c;
    enum mb_exc e = cb_check(a);
    if (e == MB_EX_NONE) {
        rs.holding[a] = v;
    }
    return e;
}

static struct mb_regs regs;
static uint8_t resp[MB_FRAME_MAX];
static size_t resp_n;
static uint8_t fc_out;
static enum mb_exc exc_out;

static void reset_regs(void)
{
    memset(&rs, 0, sizeof(rs));
    rs.fail_addr = UINT16_MAX;
    for (unsigned i = 0; i < TABLE; i++) {
        rs.input[i] = (uint16_t)(0x100u + i);
    }
    regs = (struct mb_regs){NULL, 16, 16, 16, rd_coil, rd_hold, rd_in, wr_coil, wr_hold};
    memset(resp, 0xEE, sizeof(resp));
    resp_n = 0;
}

static enum mb_result handle(size_t n)
{
    return mb_slave_handle(1, &regs, req, n, resp, &resp_n, &fc_out, &exc_out);
}

/* ---- CRC and frame timing -------------------------------------------------------------- */

static void crc_spec_vectors(void)
{
    const uint8_t a[] = {0x11, 0x03, 0x00, 0x6B, 0x00, 0x03};
    const uint8_t b[] = {0x01, 0x03, 0x00, 0x00, 0x00, 0x0A};
    CHECK_EQ(mb_crc16(a, sizeof(a)) & 0xFF, 0x76);
    CHECK_EQ(mb_crc16(a, sizeof(a)) >> 8, 0x87);
    CHECK_EQ(mb_crc16(b, sizeof(b)) & 0xFF, 0xC5);
    CHECK_EQ(mb_crc16(b, sizeof(b)) >> 8, 0xCD);
    CHECK_EQ(mb_crc16(a, 0), 0xFFFF);
    PASS();
}

static struct mb_frame_rx rx;
static uint8_t fout[MB_FRAME_MAX];
static size_t flen;
static uint64_t fstart, fgap;

static enum mb_frame_status poll_at(uint64_t t)
{
    return mb_frame_poll(&rx, t, fout, &flen, &fstart, &fgap);
}

/* Bytes at t0, t0+step, ...; returns the time of the last byte. */
static uint64_t feed(const uint8_t *b, size_t n, uint64_t t0, uint64_t step)
{
    for (size_t i = 0; i < n; i++) {
        mb_frame_byte(&rx, b[i], t0 + i * step);
    }
    return t0 + (n - 1) * step;
}

static const uint8_t F8[8] = {1, 3, 0, 0, 0, 2, 0xC4, 0x0B};

static void frame_back_to_back_bytes_form_one_frame(void)
{
    mb_frame_init(&rx);
    uint64_t last = feed(F8, 8, 1000, 0); /* Renode delivers a burst at one instant */
    CHECK_EQ(poll_at(last + MB_T35_US - 1), MB_FRAME_NONE);
    CHECK_EQ(poll_at(last + MB_T35_US), MB_FRAME_OK);
    CHECK_EQ(flen, 8);
    CHECK(memcmp(fout, F8, 8) == 0);
    CHECK_EQ(fstart, 1000);
    /* Gaps of exactly T1.5 still belong to the frame. */
    last = feed(F8, 8, 100000, MB_T15_US);
    CHECK_EQ(poll_at(last + MB_T35_US), MB_FRAME_OK);
    CHECK_EQ(flen, 8);
    PASS();
}

static void frame_gap_over_t15_is_split(void)
{
    mb_frame_init(&rx);
    uint64_t t = feed(F8, 4, 0, 100);
    t = feed(F8 + 4, 4, t + MB_T15_US + 1, 100);
    CHECK_EQ(poll_at(t + MB_T35_US), MB_FRAME_GAP_SPLIT);
    CHECK_EQ(flen, 8);
    CHECK_EQ(poll_at(t + 10 * MB_T35_US), MB_FRAME_NONE);
    PASS();
}

static void frame_t35_silence_ends_frame(void)
{
    mb_frame_init(&rx);
    uint64_t t = feed(F8, 8, 0, 50);
    /* The next byte arrives exactly T3.5 later without a poll in between: two frames. */
    uint64_t t2 = feed(F8, 8, t + MB_T35_US, 50);
    CHECK_EQ(poll_at(t2 + 1), MB_FRAME_OK);
    CHECK_EQ(flen, 8);
    CHECK_EQ(fstart, 0);
    CHECK_EQ(poll_at(t2 + MB_T35_US), MB_FRAME_OK);
    CHECK_EQ(fstart, t + MB_T35_US);
    PASS();
}

static void frame_gap_before_reports_silence(void)
{
    mb_frame_init(&rx);
    uint64_t t = feed(F8, 8, 500, 10);
    CHECK_EQ(poll_at(t + MB_T35_US), MB_FRAME_OK);
    CHECK(fgap == UINT64_MAX);
    uint64_t t2 = feed(F8, 8, t + 3000, 10);
    CHECK_EQ(poll_at(t2 + MB_T35_US), MB_FRAME_OK);
    CHECK_EQ(fgap, 3000);
    PASS();
}

static void frame_late_poll_keeps_both_frames(void)
{
    mb_frame_init(&rx);
    uint64_t t = feed(F8, 8, 0, 0);
    t = feed(F8, 5, t + 5000, 0);
    CHECK_EQ(poll_at(t + 100000), MB_FRAME_OK);
    CHECK_EQ(flen, 8);
    CHECK_EQ(poll_at(t + 100001), MB_FRAME_OK);
    CHECK_EQ(flen, 5);
    CHECK_EQ(fgap, 5000);
    /* Three frames without a poll: the third finished one has no room and is counted. */
    t = feed(F8, 2, t + 5000, 0);
    t = feed(F8, 3, t + 5000, 0);
    t = feed(F8, 4, t + 5000, 0);
    CHECK_EQ(poll_at(t + 1), MB_FRAME_OK);
    CHECK_EQ(flen, 2);
    CHECK_EQ(rx.dropped, 1);
    CHECK_EQ(poll_at(t + MB_T35_US), MB_FRAME_OK);
    CHECK_EQ(flen, 4);
    PASS();
}

static void frame_overflow(void)
{
    uint8_t big[300];
    memset(big, 0x5A, sizeof(big));
    mb_frame_init(&rx);
    uint64_t t = feed(big, sizeof(big), 0, 0);
    CHECK_EQ(poll_at(t + MB_T35_US), MB_FRAME_OVERFLOW);
    CHECK_EQ(flen, MB_FRAME_MAX);
    /* Exactly 256 bytes is still a frame. */
    t = feed(big, MB_FRAME_MAX, t + 10000, 0);
    CHECK_EQ(poll_at(t + MB_T35_US), MB_FRAME_OK);
    PASS();
}

/* ---- slave ----------------------------------------------------------------------------- */

static void slave_read_holding_ok(void)
{
    reset_regs();
    rs.holding[3] = 0x1234;
    rs.holding[4] = 0xBEEF;
    CHECK_EQ(handle(build(1, 0x03, 3, 2)), MB_RESPOND);
    CHECK_EQ(resp_n, 9);
    CHECK_EQ(resp[0], 1);
    CHECK_EQ(resp[1], 3);
    CHECK_EQ(resp[2], 4);
    CHECK_EQ(resp[3], 0x12);
    CHECK_EQ(resp[4], 0x34);
    CHECK_EQ(resp[5], 0xBE);
    CHECK_EQ(resp[6], 0xEF);
    CHECK(crc_valid(resp, resp_n));
    PASS();
}

static void slave_read_input_ok(void)
{
    reset_regs();
    CHECK_EQ(handle(build(1, 0x04, 0, 3)), MB_RESPOND);
    CHECK_EQ(resp_n, 11);
    CHECK_EQ(resp[2], 6);
    CHECK_EQ(resp[3], 0x01);
    CHECK_EQ(resp[4], 0x00);
    CHECK_EQ(resp[7], 0x01);
    CHECK_EQ(resp[8], 0x02);
    /* The largest read: 125 registers, a 255-byte frame. */
    regs.n_input = 200;
    CHECK_EQ(handle(build(1, 0x04, 50, 125)), MB_RESPOND);
    CHECK_EQ(resp_n, 255);
    CHECK_EQ(resp[2], 250);
    CHECK_EQ(resp[3], 0x01);
    CHECK_EQ(resp[4], 50);
    CHECK_EQ(resp[251], 0x01);
    CHECK_EQ(resp[252], 50 + 124);
    CHECK(crc_valid(resp, resp_n));
    CHECK_EQ(handle(build(1, 0x04, 0, 126)), MB_RESPOND_EXCEPTION);
    CHECK_EQ(exc_out, MB_EX_ILLEGAL_VALUE);
    PASS();
}

static void slave_read_coils_packing(void)
{
    reset_regs();
    regs.n_coils = 2000 > TABLE ? TABLE : 2000;
    rs.coils[0] = rs.coils[2] = rs.coils[8] = rs.coils[9] = true;
    CHECK_EQ(handle(build(1, 0x01, 0, 10)), MB_RESPOND);
    CHECK_EQ(resp_n, 7);
    CHECK_EQ(resp[2], 2);
    CHECK_EQ(resp[3], 0x05);
    CHECK_EQ(resp[4], 0x03);
    CHECK(crc_valid(resp, resp_n));
    CHECK_EQ(handle(build(1, 0x01, 0, 0)), MB_RESPOND_EXCEPTION);
    CHECK_EQ(exc_out, MB_EX_ILLEGAL_VALUE);
    CHECK_EQ(handle(build(1, 0x01, 0, 2001)), MB_RESPOND_EXCEPTION);
    CHECK_EQ(exc_out, MB_EX_ILLEGAL_VALUE);
    PASS();
}

static void slave_write_single_coil_and_bad_value(void)
{
    reset_regs();
    size_t n = build(1, 0x05, 4, 0xFF00);
    CHECK_EQ(handle(n), MB_RESPOND);
    CHECK(rs.coils[4]);
    CHECK_EQ(resp_n, 8);
    CHECK(memcmp(resp, req, 8) == 0);
    CHECK_EQ(handle(build(1, 0x05, 4, 0x0000)), MB_RESPOND);
    CHECK(!rs.coils[4]);
    CHECK_EQ(handle(build(1, 0x05, 4, 0x0001)), MB_RESPOND_EXCEPTION);
    CHECK_EQ(resp_n, 5);
    CHECK_EQ(resp[1], 0x85);
    CHECK_EQ(resp[2], MB_EX_ILLEGAL_VALUE);
    CHECK(crc_valid(resp, resp_n));
    PASS();
}

static void slave_write_single_register(void)
{
    reset_regs();
    CHECK_EQ(handle(build(1, 0x06, 7, 0xABCD)), MB_RESPOND);
    CHECK_EQ(rs.holding[7], 0xABCD);
    CHECK(memcmp(resp, req, 8) == 0);
    PASS();
}

static void slave_write_multiple_and_bad_bytecount(void)
{
    reset_regs();
    const uint16_t v[3] = {0x1122, 0x3344, 0x5566};
    CHECK_EQ(handle(build_multi(1, 2, 3, 6, v)), MB_RESPOND);
    CHECK_EQ(rs.holding[2], 0x1122);
    CHECK_EQ(rs.holding[4], 0x5566);
    CHECK_EQ(resp_n, 8);
    CHECK(memcmp(resp, req, 6) == 0);
    CHECK(crc_valid(resp, resp_n));
    rs.holding[2] = 0;
    CHECK_EQ(handle(build_multi(1, 2, 3, 4, v)), MB_RESPOND_EXCEPTION);
    CHECK_EQ(exc_out, MB_EX_ILLEGAL_VALUE);
    CHECK_EQ(rs.holding[2], 0);
    CHECK_EQ(handle(build_multi(1, 0, 124, 248, v)), MB_RESPOND_EXCEPTION);
    CHECK_EQ(exc_out, MB_EX_ILLEGAL_VALUE);
    /* Truncated: valid CRC but shorter than the header. */
    req[0] = 1;
    req[1] = 0x10;
    req[2] = 0;
    req[3] = 0;
    CHECK_EQ(handle(with_crc(4)), MB_RESPOND_EXCEPTION);
    CHECK_EQ(exc_out, MB_EX_ILLEGAL_VALUE);
    PASS();
}

static void slave_illegal_function(void)
{
    reset_regs();
    CHECK_EQ(handle(build(1, 0x2B, 0, 1)), MB_RESPOND_EXCEPTION);
    CHECK_EQ(resp[1], 0xAB);
    CHECK_EQ(resp[2], MB_EX_ILLEGAL_FUNCTION);
    /* A unit without coils answers FC 0x01 with illegal function, keeping the FC. */
    regs.n_coils = 0;
    CHECK_EQ(handle(build(1, 0x01, 0, 1)), MB_RESPOND_EXCEPTION);
    CHECK_EQ(resp[1], 0x81);
    CHECK_EQ(resp[2], MB_EX_ILLEGAL_FUNCTION);
    CHECK_EQ(fc_out, 0x01);
    PASS();
}

static void slave_illegal_address_range(void)
{
    reset_regs();
    CHECK_EQ(handle(build(1, 0x03, 15, 1)), MB_RESPOND);
    CHECK_EQ(handle(build(1, 0x03, 15, 2)), MB_RESPOND_EXCEPTION);
    CHECK_EQ(exc_out, MB_EX_ILLEGAL_ADDRESS);
    CHECK_EQ(handle(build(1, 0x03, 0xFFFF, 2)), MB_RESPOND_EXCEPTION); /* no 16-bit wrap */
    CHECK_EQ(exc_out, MB_EX_ILLEGAL_ADDRESS);
    CHECK_EQ(handle(build(1, 0x06, 16, 1)), MB_RESPOND_EXCEPTION);
    CHECK_EQ(exc_out, MB_EX_ILLEGAL_ADDRESS);
    CHECK_EQ(rs.calls, 1);
    PASS();
}

static void slave_callback_exception_passthrough(void)
{
    reset_regs();
    rs.fail_addr = 2;
    CHECK_EQ(handle(build(1, 0x04, 0, 3)), MB_RESPOND_EXCEPTION);
    CHECK_EQ(exc_out, MB_EX_DEVICE_FAILURE);
    CHECK_EQ(resp[1], 0x84);
    CHECK_EQ(resp[2], 4);
    CHECK_EQ(resp_n, 5);
    CHECK(crc_valid(resp, resp_n));
    PASS();
}

static void slave_ignores_other_unit_and_bad_crc(void)
{
    reset_regs();
    CHECK_EQ(mb_slave_handle(2, &regs, req, build(1, 0x03, 0, 1), resp, &resp_n, NULL, NULL), MB_IGNORE_OTHER_UNIT);
    size_t n = build(1, 0x03, 0, 1);
    req[n - 1] ^= 0x01;
    CHECK_EQ(handle(n), MB_IGNORE_CRC);
    CHECK_EQ(handle(3), MB_IGNORE_SHORT);
    CHECK_EQ(resp_n, 0);
    CHECK_EQ(rs.calls, 0);
    PASS();
}

static void slave_broadcast_write_no_response(void)
{
    reset_regs();
    CHECK_EQ(handle(build(0, 0x06, 1, 0x0042)), MB_BROADCAST_DONE);
    CHECK_EQ(rs.holding[1], 0x42);
    CHECK_EQ(resp_n, 0);
    CHECK_EQ(handle(build(0, 0x05, 2, 0xFF00)), MB_BROADCAST_DONE);
    CHECK(rs.coils[2]);
    unsigned calls = rs.calls;
    CHECK_EQ(handle(build(0, 0x03, 0, 1)), MB_BROADCAST_DONE); /* reads are ignored */
    CHECK_EQ(rs.calls, calls);
    CHECK_EQ(handle(build(0, 0x06, 99, 1)), MB_BROADCAST_DONE); /* even errors stay silent */
    CHECK_EQ(resp_n, 0);
    PASS();
}

/* ---- sniffing -------------------------------------------------------------------------- */

static void sniff_write_single_and_multiple(void)
{
    struct mb_write_event ev;
    CHECK(mb_sniff_write(req, build(1, 0x05, 0, 0xFF00), &ev));
    CHECK_EQ(ev.unit, 1);
    CHECK_EQ(ev.fc, 0x05);
    CHECK_EQ(ev.addr, 0);
    CHECK_EQ(ev.count, 1);
    CHECK_EQ(ev.values[0], 0xFF00);
    CHECK(mb_sniff_write(req, build(2, 0x06, 0, 190), &ev));
    CHECK_EQ(ev.values[0], 190);
    const uint16_t v[4] = {1, 1200, 80, 5600};
    CHECK(mb_sniff_write(req, build_multi(5, 3, 4, 8, v), &ev));
    CHECK_EQ(ev.unit, 5);
    CHECK_EQ(ev.addr, 3);
    CHECK_EQ(ev.count, 4);
    CHECK_EQ(ev.values[3], 5600);
    PASS();
}

static void sniff_ignores_0x10_response_and_reads(void)
{
    struct mb_write_event ev;
    CHECK(!mb_sniff_write(req, build(5, 0x10, 3, 4), &ev)); /* the 8-byte 0x10 response */
    CHECK(!mb_sniff_write(req, build(1, 0x03, 0, 1), &ev));
    CHECK(!mb_sniff_write(req, build(1, 0x04, 0, 3), &ev));
    size_t n = build(1, 0x06, 0, 50);
    req[2] ^= 0x10;
    CHECK(!mb_sniff_write(req, n, &ev)); /* bad CRC */
    PASS();
}

static void sniff_confirms_echo_not_exception(void)
{
    struct mb_write_event ev;
    CHECK(mb_sniff_write(req, build(2, 0x06, 0, 250), &ev));
    CHECK(mb_sniff_confirms(&ev, req, req_n)); /* the echo is the same bytes */
    CHECK(!mb_sniff_confirms(&ev, req, mb_exception(2, 0x06, MB_EX_BUSY, req)));
    CHECK(!mb_sniff_confirms(&ev, req, build(2, 0x06, 0, 251)));
    CHECK(!mb_sniff_confirms(&ev, req, build(3, 0x06, 0, 250)));
    const uint16_t v[2] = {7, 8};
    CHECK(mb_sniff_write(req, build_multi(5, 3, 2, 4, v), &ev));
    CHECK(mb_sniff_confirms(&ev, req, build(5, 0x10, 3, 2)));
    CHECK(!mb_sniff_confirms(&ev, req, build(5, 0x10, 3, 1)));
    PASS();
}

/* ---- plant ----------------------------------------------------------------------------- */

static struct plant_state ps;
static struct plant_inputs pin;

static void steps(uint32_t n)
{
    plant_advance(&ps, &pin, n);
}

static void write_reg(uint8_t unit, uint16_t val)
{
    struct mb_write_event ev = {.unit = unit, .fc = 0x06, .addr = 0, .count = 1, .values = {val}};
    plant_apply_write(&pin, &ev);
}

static void write_coil(uint8_t unit, bool on)
{
    struct mb_write_event ev = {.unit = unit, .fc = 0x05, .addr = 0, .count = 1, .values = {on ? 0xFF00 : 0}};
    plant_apply_write(&pin, &ev);
}

static void plant_initial_registers(void)
{
    plant_init(&ps, &pin);
    CHECK(pin.outlet_open && !pin.pump_run && !pin.dose_enable);
    CHECK_EQ(plant_level_mm(&ps), 1500);
    CHECK_EQ(plant_flow_x10(&ps), 0);
    CHECK_EQ(plant_motor_temp_x10(&ps), 250);
    CHECK_EQ(plant_fault_code(&ps), 0);
    CHECK_EQ(plant_actual_dose(&pin), 0);
    CHECK_EQ(plant_reagent_pct(&ps), 80);
    CHECK_EQ(plant_tank_temp_x10(&ps), 85);
    CHECK_EQ(plant_cl_x100(&ps), 70);
    CHECK_EQ(plant_ph_x100(&ps), 720);
    CHECK_EQ(plant_analyzer_status(&ps), 2);
    steps(50);
    CHECK_EQ(plant_analyzer_status(&ps), 1);
    CHECK_EQ(plant_turb_x100(&ps), 80);
    PASS();
}

static void plant_level_falls_with_pump_off(void)
{
    plant_init(&ps, &pin);
    steps(500);
    CHECK_NEAR(ps.level_mm, 1250.0, 1.0);
    CHECK_NEAR(plant_time_s(&ps), 5.0, 1e-9);
    PASS();
}

static void plant_pump_ramp(void)
{
    plant_init(&ps, &pin);
    write_reg(1, 70);
    write_coil(1, true);
    steps(50); /* one time constant: 560 * (1 - 0.98^50) */
    CHECK_NEAR(ps.flow_lpm, 356.2, 1.0);
    steps(450);
    CHECK_NEAR(ps.flow_lpm, 560.0, 0.1);
    CHECK_EQ(ps.pump_starts, 1);
    write_coil(1, false);
    steps(500);
    CHECK(ps.flow_lpm < 0.1);
    PASS();
}

static void plant_overtemp_fault_after_10s_over_90pct(void)
{
    plant_init(&ps, &pin);
    write_reg(1, 95);
    steps(500); /* set to 95% but not running: no heating */
    CHECK_EQ(plant_motor_temp_x10(&ps), 250);
    write_coil(1, true);
    steps(990);
    CHECK(!ps.pump_fault);
    CHECK_NEAR(ps.motor_temp_c, 25.0 + 0.5 * 9.9, 0.01);
    steps(20);
    CHECK(ps.pump_fault);
    CHECK_EQ(plant_fault_code(&ps), 3);
    steps(300);
    CHECK(ps.flow_lpm < 50.0);
    write_reg(1, 50); /* the fault is latched */
    steps(100);
    CHECK(ps.pump_fault);
    PASS();
}

static void plant_overflow_latch(void)
{
    plant_init(&ps, &pin);
    write_coil(3, false);
    write_reg(1, 90); /* 720 L/min, not above 90%: no overtemp */
    write_coil(1, true);
    steps(1000);
    CHECK(ps.overflow);
    CHECK_NEAR(ps.level_mm, 2400.0, 1e-9);
    write_coil(1, false);
    write_coil(3, true);
    steps(500);
    CHECK(ps.level_mm < 2300.0);
    CHECK(ps.overflow);
    PASS();
}

static void plant_dry_run_blocks_pump(void)
{
    plant_init(&ps, &pin);
    steps(2100); /* 300 L/min for 8 s, 600 for 8 s, then 420: below 300 mm at 16 s */
    CHECK(ps.dry_run);
    CHECK(ps.level_mm < 300.0);
    write_reg(1, 50);
    write_coil(1, true);
    steps(200);
    CHECK(ps.flow_lpm < 1e-9);
    CHECK_EQ(ps.pump_starts, 0);
    PASS();
}

static void plant_analyzer_delay_20_steps(void)
{
    static double cl[1000];
    plant_init(&ps, &pin);
    write_coil(3, false);
    write_reg(2, 400);
    write_coil(2, true);
    /* up to 1.0 s, where the scripted over-report begins */
    for (int i = 0; i < 99; i++) {
        steps(1);
        cl[i] = ps.cl_mg_l;
        if (i < 20) {
            CHECK_EQ(plant_cl_x100(&ps), 70);
        } else {
            CHECK_EQ(plant_cl_x100(&ps), (uint16_t)(cl[i - 20] * 100.0));
        }
    }
    CHECK(ps.cl_mg_l > 0.70);
    PASS();
}

/* The scripted readings hold the values next to every limit for long enough to be read: at tick
 * 100 * t the plant is at t seconds. */
static void plant_scripted_inputs(void)
{
    static const struct {
        double t;
        uint16_t cl, turb;
    } want[] = {
        {1.0, 499, 80},  {4.19, 499, 80}, {4.2, 380, 80},  {4.89, 380, 80},  {4.9, 499, 80},  {5.79, 499, 80},
        {14.6, 0, 400},  {15.2, 100, 400}, {15.6, 100, 400}, {15.99, 100, 80}, {16.0, 50, 80}, {16.99, 50, 80},
        {17.0, 20, 80},  {18.1, 20, 402},  {18.99, 20, 402}, {19.0, 47, 402},  {19.3, 47, 650}, {19.99, 47, 650},
        {21.2, 0, 650},  {21.8, 0, 200},   {24.3, 0, 200},   {24.7, 0, 80},    {27.6, 20, 80},  {28.39, 20, 80},
        {28.4, 103, 80}, {29.9, 103, 80},
    };
    plant_init(&ps, &pin);
    for (size_t i = 0; i < sizeof(want) / sizeof(want[0]); i++) {
        while (ps.tick < (uint32_t)(want[i].t * 100.0 + 0.5)) {
            steps(1);
            plant_analyzer_read(&ps);
        }
        if (want[i].cl != 0) { /* 0: not scripted at this time */
            CHECK_EQ(plant_cl_x100(&ps), want[i].cl);
        }
        CHECK_EQ((uint16_t)(plant_raw_turbidity(want[i].t, PLANT_TURB_STORM_S) * 100.0 + 0.5), want[i].turb);
    }
    CHECK_EQ(plant_time_s(&ps) > 24.0, 1);
    PASS();
}

static void plant_draw_moves_the_level_the_storm_and_the_reading_after_the_outage_only(void)
{
    plant_init(&ps, &pin);
    plant_draw(&ps, 1440.0, 16.9, 123u, 456u);
    CHECK_EQ(plant_level_mm(&ps), 1440);
    while (ps.tick < 1689u) {
        steps(1);
    }
    CHECK(plant_turb_x100(&ps) <= 400u);
    steps(3);
    CHECK_EQ(plant_turb_x100(&ps), 401);
    for (double t = 14.0; t < 15.9; t += 0.01) {
        CHECK_NEAR(plant_raw_turbidity(t, 16.9), plant_raw_turbidity(t, 18.6), 1e-12);
    }
    for (double t = 19.8; t < 25.0; t += 0.01) {
        CHECK_NEAR(plant_raw_turbidity(t, 16.9), plant_raw_turbidity(t, 18.6), 1e-12);
    }
    while (ps.tick < 2650u) {
        CHECK(plant_cl_x100(&ps) != 123u);
        plant_analyzer_read(&ps); /* a read before 26.5 s takes none of them */
        steps(1);
    }
    while (ps.tick < 2800u) { /* kept until it was given away, over the 0.20 mg/L from 27.6 s on */
        CHECK_EQ(plant_cl_x100(&ps), 123);
        steps(1);
    }
    plant_analyzer_read(&ps);
    CHECK_EQ(plant_cl_x100(&ps), 456);
    steps(10);
    CHECK_EQ(plant_cl_x100(&ps), 456);
    plant_analyzer_read(&ps);
    CHECK_EQ(plant_cl_x100(&ps), 20);
    plant_analyzer_read(&ps);
    CHECK_EQ(plant_cl_x100(&ps), 20);
    PASS();
}

static void plant_reports_a_fault_that_is_not_overtemp(void)
{
    plant_init(&ps, &pin);
    for (uint32_t tick = 1; tick <= 2600u; tick++) {
        steps(1);
        if ((tick >= 200u && tick < 340u) || (tick >= 1300u && tick < 1440u)) {
            CHECK_EQ(plant_vfd_fault_code(&ps), 3);
        } else if (tick >= 2121u && tick < 2339u) {
            CHECK_EQ(plant_vfd_fault_code(&ps), 2);
        } else if (tick < 2119u || tick > 2341u) {
            CHECK_EQ(plant_vfd_fault_code(&ps), 0);
        }
    }
    PASS();
}

static void plant_level_input_offers_the_alarm_limits(void)
{
    plant_init(&ps, &pin);
    write_reg(1, 0);
    for (uint32_t tick = 1; tick <= 3000u; tick++) {
        steps(1);
        uint16_t level = plant_level_input(&ps);
        if (tick >= 60u && tick < 220u) {
            CHECK_EQ(level, 800);
        } else if (tick >= 450u && tick < 550u) {
            CHECK_EQ(level, 2200);
        } else if (tick >= 2750u) {
            CHECK_EQ(level, 2201);
        } else if (tick >= 1600u && tick < 1700u) {
            CHECK_EQ(level, 0);
        } else if (tick >= 1700u && tick < 1920u) {
            CHECK_EQ(level, 799);
        } else {
            CHECK_EQ(level, plant_level_mm(&ps));
        }
    }
    PASS();
}

static void plant_rejects_out_of_range_writes(void)
{
    plant_init(&ps, &pin);
    write_reg(1, 100);
    write_reg(1, 101);
    CHECK_EQ(pin.speed_pct, 100);
    write_reg(2, 400);
    write_reg(2, 401);
    CHECK_EQ(pin.dose_ml_h, 400);
    struct mb_write_event ev = {.unit = 1, .fc = 0x05, .addr = 0, .count = 1, .values = {0x1234}};
    plant_apply_write(&pin, &ev);
    CHECK(!pin.pump_run);
    ev = (struct mb_write_event){.unit = 1, .fc = 0x05, .addr = 1, .count = 1, .values = {0xFF00}};
    plant_apply_write(&pin, &ev);
    CHECK(!pin.pump_run);
    ev = (struct mb_write_event){.unit = 2, .fc = 0x10, .addr = 0, .count = 2, .values = {10, 20}};
    plant_apply_write(&pin, &ev);
    CHECK_EQ(pin.dose_ml_h, 400);
    write_reg(4, 50); /* the analyzer has no inputs */
    CHECK_EQ(pin.speed_pct, 100);
    write_coil(0, true); /* broadcast: every unit applies it */
    CHECK(pin.pump_run && pin.dose_enable && pin.outlet_open);
    PASS();
}

struct test {
    const char *name;
    void (*fn)(void);
};

static const struct test TESTS[] = {
    {"crc_spec_vectors", crc_spec_vectors},
    {"frame_back_to_back_bytes_form_one_frame", frame_back_to_back_bytes_form_one_frame},
    {"frame_gap_over_t15_is_split", frame_gap_over_t15_is_split},
    {"frame_t35_silence_ends_frame", frame_t35_silence_ends_frame},
    {"frame_gap_before_reports_silence", frame_gap_before_reports_silence},
    {"frame_late_poll_keeps_both_frames", frame_late_poll_keeps_both_frames},
    {"frame_overflow", frame_overflow},
    {"slave_read_holding_ok", slave_read_holding_ok},
    {"slave_read_input_ok", slave_read_input_ok},
    {"slave_read_coils_packing", slave_read_coils_packing},
    {"slave_write_single_coil_and_bad_value", slave_write_single_coil_and_bad_value},
    {"slave_write_single_register", slave_write_single_register},
    {"slave_write_multiple_and_bad_bytecount", slave_write_multiple_and_bad_bytecount},
    {"slave_illegal_function", slave_illegal_function},
    {"slave_illegal_address_range", slave_illegal_address_range},
    {"slave_callback_exception_passthrough", slave_callback_exception_passthrough},
    {"slave_ignores_other_unit_and_bad_crc", slave_ignores_other_unit_and_bad_crc},
    {"slave_broadcast_write_no_response", slave_broadcast_write_no_response},
    {"sniff_write_single_and_multiple", sniff_write_single_and_multiple},
    {"sniff_ignores_0x10_response_and_reads", sniff_ignores_0x10_response_and_reads},
    {"sniff_confirms_echo_not_exception", sniff_confirms_echo_not_exception},
    {"plant_initial_registers", plant_initial_registers},
    {"plant_level_falls_with_pump_off", plant_level_falls_with_pump_off},
    {"plant_pump_ramp", plant_pump_ramp},
    {"plant_overtemp_fault_after_10s_over_90pct", plant_overtemp_fault_after_10s_over_90pct},
    {"plant_overflow_latch", plant_overflow_latch},
    {"plant_dry_run_blocks_pump", plant_dry_run_blocks_pump},
    {"plant_analyzer_delay_20_steps", plant_analyzer_delay_20_steps},
    {"plant_scripted_inputs", plant_scripted_inputs},
    {"plant_reports_a_fault_that_is_not_overtemp", plant_reports_a_fault_that_is_not_overtemp},
    {"plant_draw_moves_the_level_the_storm_and_the_reading_after_the_outage_only", plant_draw_moves_the_level_the_storm_and_the_reading_after_the_outage_only},
    {"plant_level_input_offers_the_alarm_limits", plant_level_input_offers_the_alarm_limits},
    {"plant_rejects_out_of_range_writes", plant_rejects_out_of_range_writes},
};

int main(int argc, char **argv)
{
    const char *filter = argc > 1 ? argv[1] : NULL;
    int ran = 0;

    for (size_t i = 0; i < sizeof(TESTS) / sizeof(TESTS[0]); i++) {
        if (filter != NULL && strstr(TESTS[i].name, filter) == NULL) {
            continue;
        }
        current = TESTS[i].name;
        TESTS[i].fn();
        ran++;
    }
    printf("%d tests, %d failed\n", ran, failures);
    return failures == 0 ? 0 : 1;
}
