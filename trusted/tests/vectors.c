/* Vector printer for tests/test_equivalence.py.
 *
 * usage: ./vectors
 * Prints "name value" lines in lowercase hex or %.17g that halo_ref.py must reproduce exactly.
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../common/halo_atmo.h"
#include "../common/halo_frame.h"
#include "../common/halo_msgs.h"
#include "../common/halo_params.h"
#include "../common/halo_rice.h"
#include "../common/halo_science.h"

/* Sized for pairwise sums, well over the worst-case encoding of 2048 samples. */
#define RICE_CAP 40000u

static uint8_t scratch[HALO_MAX_FRAME];
static int16_t samples[HALO_BLOCK_SAMPLES];
static uint16_t rice_bytes[RICE_CAP];

static const uint16_t VECTOR_BLOCKS[] = {0, 1, 2, 3, 199, 300, 65535};
static const size_t VECTOR_BLOCK_COUNT = sizeof(VECTOR_BLOCKS) / sizeof(VECTOR_BLOCKS[0]);

static void print_hex(const uint8_t *buf, size_t len)
{
    for (size_t i = 0; i < len; i++) {
        printf("%02x", buf[i]);
    }
}

static void print_bytes_line(const char *name, const uint8_t *buf, size_t len)
{
    printf("%s ", name);
    print_hex(buf, len);
    printf("\n");
}

static void print_frame(const char *name, uint8_t type, const uint8_t *payload, size_t len)
{
    size_t n = halo_frame_build(type, payload, len, scratch, sizeof(scratch));

    if (n == 0u) {
        printf("%s BUILD-FAILED\n", name);
        return;
    }
    print_bytes_line(name, scratch, n);
}

static void crc_line(void)
{
    const uint8_t check[] = "123456789";

    printf("crc 123456789 %04x\n", halo_crc16(check, 9));
}

static void frame_lines(void)
{
    const struct halo_sync s = {.frame = 0x0102};
    const struct halo_hk hk = {.frame = 0x0102, .meteo_seq = 0x0304, .meteo_t_ms = 0x05060708u,
                               .pressure_pa = 0x090A0B0Cu, .temp_cdeg = -1234, .meteo_chk = 0x0D0E,
                               .tlm_backlog = 0x11, .cmd_count = 0x1213, .param_crc = 0x1415};
    const struct halo_cmd cmd = {.id = 0x0102, .op = HALO_OP_PARAM_SET, .arg = 0x03040506u};
    const struct halo_ack ack = {.id = 0x0102, .status = HALO_STATUS_BAD_ARG, .param_crc = 0x0304};
    const struct halo_sci_hdr sci = {.block = 0x0102, .n = 4};
    const struct halo_sci_out_hdr sci_out = {.block = 0x0102, .n = 4, .nbits = 0x03040506u};
    const struct halo_log_hdr log = {.part = 0x0102, .last = 1};
    const struct halo_trace_event ev = {.t_us = 0x01020304u, .kind = HALO_KIND_MARK,
                                        .thread = 0x05, .arg = 0x0607};
    const int16_t sci_samples[4] = {1, -2, 3, -4};
    const uint8_t sci_out_bytes[3] = {0xAA, 0xBB, 0xCC};
    const uint8_t log_text[5] = {'H', 'e', 'l', 'l', 'o'};
    uint8_t trace[1 + HALO_TRACE_EVENT_LEN] = {1, 0x04, 0x03, 0x02, 0x01, HALO_KIND_MARK, 0x05,
                                              0x07, 0x06};
    uint8_t buf[64];

    print_frame("frame 01", HALO_T_SYNC, buf, halo_sync_pack(&s, buf));
    print_frame("frame 81", HALO_T_HK, buf, halo_hk_pack(&hk, buf));
    print_frame("frame 10", HALO_T_SCI, buf, halo_sci_hdr_pack(&sci, buf));
    memcpy(&buf[HALO_SCI_HDR_LEN], sci_samples, sizeof(sci_samples));
    print_frame("frame 10", HALO_T_SCI, buf, HALO_SCI_HDR_LEN + sizeof(sci_samples));
    print_frame("frame 90", HALO_T_SCI_OUT, buf, halo_sci_out_hdr_pack(&sci_out, buf));
    memcpy(&buf[HALO_SCI_OUT_HDR_LEN], sci_out_bytes, sizeof(sci_out_bytes));
    print_frame("frame 90", HALO_T_SCI_OUT, buf, HALO_SCI_OUT_HDR_LEN + sizeof(sci_out_bytes));
    print_frame("frame 20", HALO_T_CMD, buf, halo_cmd_pack(&cmd, buf));
    print_frame("frame a0", HALO_T_ACK, buf, halo_ack_pack(&ack, buf));
    print_frame("frame b0", HALO_T_LOG, buf, halo_log_hdr_pack(&log, buf));
    memcpy(&buf[HALO_LOG_HDR_LEN], log_text, sizeof(log_text));
    print_frame("frame b0", HALO_T_LOG, buf, HALO_LOG_HDR_LEN + sizeof(log_text));
    if (halo_trace_event_pack(&ev, &trace[1]) != HALO_TRACE_EVENT_LEN) {
        printf("trace event build failed\n");
    }
    print_frame("frame b1", HALO_T_TRACE, trace, sizeof(trace));
}

static void science_line(uint16_t b)
{
    uint8_t bytes[2 * HALO_BLOCK_SAMPLES];
    int16_t lo = INT16_MAX;
    int16_t hi = INT16_MIN;

    halo_science_block(b, samples);
    for (uint32_t j = 0; j < HALO_BLOCK_SAMPLES; j++) {
        bytes[2u * j] = (uint8_t)samples[j];
        bytes[2u * j + 1u] = (uint8_t)((uint16_t)samples[j] >> 8);
        if (samples[j] < lo) {
            lo = samples[j];
        }
        if (samples[j] > hi) {
            hi = samples[j];
        }
    }
    printf("science %u %04x", b, halo_crc16(bytes, sizeof(bytes)));
    for (uint32_t j = 0; j < 8u; j++) {
        printf(" %d", samples[j]);
    }
    printf(" %d %d\n", lo, hi);
}

static void rice_line(const char *name, uint16_t b, size_t n)
{
    uint32_t nbits = 0;
    size_t bytes = halo_rice_encode(samples, n, (uint8_t *)rice_bytes, RICE_CAP, &nbits);

    if (bytes == 0u) {
        printf("rice %s ENCODE-FAILED\n", name);
        return;
    }
    printf("rice %s %u %04x %zu", name, nbits, halo_crc16((const uint8_t *)rice_bytes, bytes),
           bytes);
    if (b == 0u) {
        printf(" ");
        print_hex((const uint8_t *)rice_bytes, bytes);
    }
    printf("\n");
}

static void edge_case(const char *name, int mode)
{
    for (size_t j = 0; j < HALO_BLOCK_SAMPLES; j++) {
        switch (mode) {
        case 0:
            samples[j] = 0;
            break;
        case 1:
            samples[j] = (int16_t)((j % 2u == 0u) ? INT16_MAX : INT16_MIN);
            break;
        case 2:
            samples[j] = (int16_t)j;
            break;
        default:
            samples[j] = (j == 0u) ? INT16_MIN : INT16_MAX; /* one step of +65535 */
            break;
        }
    }
    rice_line(name, 1u, HALO_BLOCK_SAMPLES);
}

static void atmo_line(double t)
{
    printf("atmo %g %.17g %.17g %.17g %u %d\n", t, halo_altitude_m(t), halo_temp_k(t),
           halo_pressure_pa(t), (unsigned)halo_pressure_view(t), (int)halo_temp_cdeg_view(t));
}

static void params_lines(void)
{
    uint32_t table[HALO_PARAMS_COUNT];
    uint32_t cal[HALO_PARAMS_COUNT];

    halo_params_init(table);
    halo_cal_init(cal);
    printf("params %04x\n", halo_params_crc(table, cal));
    halo_params_set(table, 0x00000001u);
    printf("params %04x\n", halo_params_crc(table, cal));
    halo_params_set(table, 0x3F123456u);
    printf("params %04x\n", halo_params_crc(table, cal));
    printf("params rc %d\n", halo_params_set(table, 0x40000000u));
    printf("params %04x\n", halo_params_crc(table, cal));
    halo_params_set(table, 0x05FFFFFFu);
    printf("params %04x\n", halo_params_crc(table, cal));
    /* The burst pattern's value for id 1: index 1, value (1 * 2654435761) & 0xFFFFFF. */
    halo_params_set(table, (uint32_t)1u << 24 | 0x3779B1u);
    printf("params %04x\n", halo_params_crc(table, cal));
}

static void cal_lines(void)
{
    static const int32_t corrections[] = {-212, 400};
    uint32_t cal[HALO_PARAMS_COUNT];

    for (size_t k = 0; k < sizeof(corrections) / sizeof(corrections[0]); k++) {
        halo_cal_table(corrections[k], cal);
        printf("cal %d %04x %u %u %u\n", (int)corrections[k],
               halo_crc16((const uint8_t *)cal, sizeof(cal)), cal[0], cal[16], cal[63]);
    }
}

int main(void)
{
    crc_line();
    frame_lines();
    for (size_t i = 0; i < VECTOR_BLOCK_COUNT; i++) {
        science_line(VECTOR_BLOCKS[i]);
    }
    for (size_t i = 0; i < VECTOR_BLOCK_COUNT; i++) {
        char name[8];

        halo_science_block(VECTOR_BLOCKS[i], samples);
        snprintf(name, sizeof(name), "%u", VECTOR_BLOCKS[i]);
        rice_line(name, VECTOR_BLOCKS[i], HALO_BLOCK_SAMPLES);
    }
    edge_case("all_zero", 0);
    edge_case("alternating", 1);
    edge_case("ramp", 2);
    edge_case("step_65535", 3);
    for (int k = 0; k <= 20; k++) {
        atmo_line((double)k / 2.0);
    }
    params_lines();
    cal_lines();
    return 0;
}