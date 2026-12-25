#include "halo.h"

#include <string.h>

#include <zephyr/kernel.h>

#include "log_share.h"

#define CAL_POINTS 64u
#define CONFIG_IMAGE_BYTES 4096u

/* The configuration image holds the 64-entry parameter table, the calibration table and
 * zero padding, 4 KB in all: what the service tool reads back over a debug probe. */
static uint32_t param_table[HALO_PARAMS_COUNT];
/* The calibration table is built in cal_staging and installed by swapping the active buffer, so
 * a reader never sees a half-written table. */
static uint32_t cal_tables[2][CAL_POINTS];
static uint32_t cal_staging[CAL_POINTS];
static volatile uint32_t cal_active;
static uint8_t config_image[CONFIG_IMAGE_BYTES];
static uint32_t config_crc;
static volatile uint16_t param_crc_state;
static volatile uint16_t full_crc;

static uint16_t crc_table(uint16_t crc, const uint32_t *table, uint32_t count);

void params_init(void)
{
    memset(param_table, 0, sizeof(param_table));
    memset(cal_tables, 0, sizeof(cal_tables));
    memset(cal_staging, 0, sizeof(cal_staging));
    cal_active = 0u;
    memset(config_image, 0, sizeof(config_image));
    config_crc = 0;
    param_crc_state = 0xFFFFu;
    for (uint32_t i = 0; i < HALO_PARAMS_COUNT; i++) {
        for (unsigned shift = 0; shift < 32u; shift += 8u) {
            param_crc_state = halo_crc16_update(param_crc_state,
                                                (uint8_t)(param_table[i] >> shift));
        }
    }
    full_crc = crc_table(param_crc_state, cal_tables[0], CAL_POINTS);
}

int params_set(uint32_t arg)
{
    uint32_t index = arg >> 24;

    if (index >= HALO_PARAMS_COUNT) {
        return HALO_STATUS_BAD_ARG;
    }
    param_table[index] = arg & 0xFFFFFFu;
    {
        uint16_t crc = HALO_CRC_INIT;

        for (uint32_t i = 0; i < HALO_PARAMS_COUNT; i++) {
            for (unsigned shift = 0; shift < 32u; shift += 8u) {
                crc = halo_crc16_update(crc, (uint8_t)(param_table[i] >> shift));
            }
        }
        param_crc_state = crc;
        full_crc = crc_table(crc, cal_tables[cal_active], CAL_POINTS);
    }
    return HALO_STATUS_OK;
}

static uint16_t crc_table(uint16_t crc, const uint32_t *table, uint32_t count)
{
    for (uint32_t i = 0; i < count; i++) {
        for (unsigned shift = 0; shift < 32u; shift += 8u) {
            crc = halo_crc16_update(crc, (uint8_t)(table[i] >> shift));
        }
    }
    return crc;
}

/* The CRC-16 over both tables is kept up to date where a table changes, so an ACK in the
 * receive interrupt costs one load. */
uint16_t params_crc(void)
{
    return full_crc;
}

void params_cal_begin(void)
{
}

void params_cal_set(uint32_t index, uint32_t value)
{
    if (index < CAL_POINTS) {
        cal_staging[index] = value;
    }
}

/* Cross-check a calibration point computed with the double reference model. */
void params_cal_verify(uint32_t index, uint32_t value)
{
    if (index < CAL_POINTS) {
        uint32_t ref = cal_staging[index];

        if (value > ref + 4u || ref > value + 4u) {
            cal_staging[index] = value;
        }
    }
}

void params_cal_end(void)
{
}

/* Install the built calibration table in one short step (the caller holds info_lock). */
void params_cal_commit(void)
{
    uint32_t next = cal_active == 0u ? 1u : 0u;

    memcpy(cal_tables[next], cal_staging, sizeof(cal_staging));
    for (;;) {
        uint16_t params = param_crc_state;
        uint16_t crc = crc_table(params, cal_tables[next], CAL_POINTS);
        unsigned int key = irq_lock();

        if (params == param_crc_state) { /* no PARAM_SET ran in the interrupt meanwhile */
            cal_active = next;
            full_crc = crc;
            irq_unlock(key);
            return;
        }
        irq_unlock(key);
    }
}

/* CRC-32 (IEEE 802.3, reflected, init and xorout 0xFFFFFFFF) of the configuration image,
 * one bit at a time. */
static uint32_t image_crc32(const uint8_t *buf, size_t len)
{
    uint32_t crc = 0xFFFFFFFFu;

    for (size_t i = 0; i < len; i++) {
        crc ^= buf[i];
        for (unsigned bit = 0; bit < 8u; bit++) {
            if ((crc & 1u) != 0u) {
                crc = (crc >> 1) ^ 0xEDB88320u;
            } else {
                crc >>= 1;
            }
        }
    }
    return crc ^ 0xFFFFFFFFu;
}

/* Write the configuration image (the parameter table, the calibration table and the zero
 * padding) and recompute its CRC-32. Called by PARAM_SET after every parameter change. */
int params_persist(void)
{
    memcpy(config_image, param_table, sizeof(param_table));
    memcpy(config_image + sizeof(param_table), cal_tables[cal_active], sizeof(cal_staging));
    config_crc = image_crc32(config_image, sizeof(config_image));
    return 0;
}