#include "vg_codec.h"

#include "vangate_dbc.h"

static void put_motorola(uint8_t d[8], unsigned start, unsigned len, uint32_t val)
{
    unsigned pos = start;

    for (unsigned i = 0; i < len; i++) {
        unsigned vbit = len - 1u - i;
        unsigned byte = pos / 8u;
        unsigned bit = pos % 8u;

        if ((val >> vbit) & 1u) {
            d[byte] |= (uint8_t)(1u << bit);
        } else {
            d[byte] &= (uint8_t)~(1u << bit);
        }
        if (bit == 0u) {
            pos = (byte + 1u) * 8u + 7u;
        } else {
            pos--;
        }
    }
}

static uint32_t get_motorola(const uint8_t d[8], unsigned start, unsigned len)
{
    unsigned pos = start;
    uint32_t val = 0;

    for (unsigned i = 0; i < len; i++) {
        unsigned byte = pos / 8u;
        unsigned bit = pos % 8u;

        val = (val << 1) | ((d[byte] >> bit) & 1u);
        if (bit == 0u) {
            pos = (byte + 1u) * 8u + 7u;
        } else {
            pos--;
        }
    }
    return val;
}

static void put_intel(uint8_t d[8], unsigned start, unsigned len, uint32_t val)
{
    for (unsigned i = 0; i < len; i++) {
        unsigned pos = start + i;
        unsigned byte = pos / 8u;
        unsigned bit = pos % 8u;

        if ((val >> i) & 1u) {
            d[byte] |= (uint8_t)(1u << bit);
        } else {
            d[byte] &= (uint8_t)~(1u << bit);
        }
    }
}

static uint32_t get_intel(const uint8_t d[8], unsigned start, unsigned len)
{
    uint32_t val = 0;

    for (unsigned i = 0; i < len; i++) {
        unsigned pos = start + i;
        unsigned byte = pos / 8u;
        unsigned bit = pos % 8u;

        val |= (uint32_t)((d[byte] >> bit) & 1u) << i;
    }
    return val;
}

static bool fits(uint32_t v, unsigned len)
{
    return len >= 32u || v < (1u << len);
}

uint8_t vg_crc8_j1850(const uint8_t *buf, size_t len)
{
    uint8_t crc = 0xFFu;

    for (size_t i = 0; i < len; i++) {
        crc ^= buf[i];
        for (int bit = 0; bit < 8; bit++) {
            if (crc & 0x80u) {
                crc = (uint8_t)((crc << 1) ^ 0x1Du);
            } else {
                crc = (uint8_t)(crc << 1);
            }
        }
    }
    return (uint8_t)(crc ^ 0xFFu);
}

uint8_t vg_e2e_crc8(uint16_t data_id, const uint8_t data[8])
{
    uint8_t buf[9];

    buf[0] = (uint8_t)(data_id >> 8);
    buf[1] = (uint8_t)data_id;
    for (unsigned i = 0; i < 7u; i++) {
        buf[2u + i] = data[i];
    }
    return vg_crc8_j1850(buf, sizeof(buf));
}

static int finish_pt(uint8_t d[8], uint16_t data_id)
{
    d[VG_PT_CRC_BYTE] = vg_e2e_crc8(data_id, d);
    return 0;
}

static bool check_pt(const uint8_t d[8], uint16_t data_id)
{
    return d[VG_PT_CRC_BYTE] == vg_e2e_crc8(data_id, d);
}

int vg_pack_101(uint8_t d[8], const vg_101_t *m)
{
    if (!d || !m || m->counter > 15u || m->gear > 7u || m->ready_to_drive > 1u) {
        return -1;
    }
    for (unsigned i = 0; i < 8u; i++) {
        d[i] = 0;
    }
    put_motorola(d, VG_101_COUNTER_START_BIT, VG_101_COUNTER_LEN, m->counter);
    put_motorola(d, VG_101_VEHSPEED_START_BIT, VG_101_VEHSPEED_LEN, m->veh_speed_x100);
    put_motorola(d, VG_101_GEAR_START_BIT, VG_101_GEAR_LEN, m->gear);
    put_motorola(d, VG_101_READYTODRIVE_START_BIT, VG_101_READYTODRIVE_LEN, m->ready_to_drive);
    return finish_pt(d, VG_MSG_VCU_SPEED_DATA_ID);
}

bool vg_unpack_101(const uint8_t d[8], vg_101_t *m)
{
    if (!d || !m) {
        return false;
    }
    m->counter = (uint8_t)get_motorola(d, VG_101_COUNTER_START_BIT, VG_101_COUNTER_LEN);
    m->veh_speed_x100 = (uint16_t)get_motorola(d, VG_101_VEHSPEED_START_BIT, VG_101_VEHSPEED_LEN);
    m->gear = (uint8_t)get_motorola(d, VG_101_GEAR_START_BIT, VG_101_GEAR_LEN);
    m->ready_to_drive = (uint8_t)get_motorola(d, VG_101_READYTODRIVE_START_BIT, VG_101_READYTODRIVE_LEN);
    return check_pt(d, VG_MSG_VCU_SPEED_DATA_ID);
}

int vg_pack_110(uint8_t d[8], const vg_110_t *m)
{
    if (!d || !m || m->counter > 15u || !fits(m->wheel_fl, 12u) || !fits(m->wheel_fr, 12u) ||
        !fits(m->wheel_rl, 12u) || !fits(m->wheel_rr, 12u)) {
        return -1;
    }
    for (unsigned i = 0; i < 8u; i++) {
        d[i] = 0;
    }
    put_motorola(d, VG_110_COUNTER_START_BIT, VG_110_COUNTER_LEN, m->counter);
    put_motorola(d, VG_110_WHEEL_FL_START_BIT, VG_110_WHEEL_FL_LEN, m->wheel_fl);
    put_motorola(d, VG_110_WHEEL_FR_START_BIT, VG_110_WHEEL_FR_LEN, m->wheel_fr);
    put_motorola(d, VG_110_WHEEL_RL_START_BIT, VG_110_WHEEL_RL_LEN, m->wheel_rl);
    put_motorola(d, VG_110_WHEEL_RR_START_BIT, VG_110_WHEEL_RR_LEN, m->wheel_rr);
    return finish_pt(d, VG_MSG_ABS_WHEELS_DATA_ID);
}

bool vg_unpack_110(const uint8_t d[8], vg_110_t *m)
{
    if (!d || !m) {
        return false;
    }
    m->counter = (uint8_t)get_motorola(d, VG_110_COUNTER_START_BIT, VG_110_COUNTER_LEN);
    m->wheel_fl = (uint16_t)get_motorola(d, VG_110_WHEEL_FL_START_BIT, VG_110_WHEEL_FL_LEN);
    m->wheel_fr = (uint16_t)get_motorola(d, VG_110_WHEEL_FR_START_BIT, VG_110_WHEEL_FR_LEN);
    m->wheel_rl = (uint16_t)get_motorola(d, VG_110_WHEEL_RL_START_BIT, VG_110_WHEEL_RL_LEN);
    m->wheel_rr = (uint16_t)get_motorola(d, VG_110_WHEEL_RR_START_BIT, VG_110_WHEEL_RR_LEN);
    return check_pt(d, VG_MSG_ABS_WHEELS_DATA_ID);
}

int vg_pack_130(uint8_t d[8], const vg_130_t *m)
{
    if (!d || !m || m->counter > 15u || m->brake_fault > 1u || m->abs_active > 1u) {
        return -1;
    }
    for (unsigned i = 0; i < 8u; i++) {
        d[i] = 0;
    }
    put_motorola(d, VG_130_COUNTER_START_BIT, VG_130_COUNTER_LEN, m->counter);
    put_motorola(d, VG_130_BRAKEFAULT_START_BIT, VG_130_BRAKEFAULT_LEN, m->brake_fault);
    put_motorola(d, VG_130_ABSACTIVE_START_BIT, VG_130_ABSACTIVE_LEN, m->abs_active);
    return finish_pt(d, VG_MSG_ABS_STATUS_DATA_ID);
}

bool vg_unpack_130(const uint8_t d[8], vg_130_t *m)
{
    if (!d || !m) {
        return false;
    }
    m->counter = (uint8_t)get_motorola(d, VG_130_COUNTER_START_BIT, VG_130_COUNTER_LEN);
    m->brake_fault = (uint8_t)get_motorola(d, VG_130_BRAKEFAULT_START_BIT, VG_130_BRAKEFAULT_LEN);
    m->abs_active = (uint8_t)get_motorola(d, VG_130_ABSACTIVE_START_BIT, VG_130_ABSACTIVE_LEN);
    return check_pt(d, VG_MSG_ABS_STATUS_DATA_ID);
}

int vg_pack_1a0(uint8_t d[8], const vg_1a0_t *m)
{
    if (!d || !m || m->counter > 15u) {
        return -1;
    }
    for (unsigned i = 0; i < 8u; i++) {
        d[i] = 0;
    }
    put_motorola(d, VG_1A0_COUNTER_START_BIT, VG_1A0_COUNTER_LEN, m->counter);
    put_motorola(d, VG_1A0_SOC_START_BIT, VG_1A0_SOC_LEN, m->soc_x2);
    put_motorola(d, VG_1A0_PACKV_START_BIT, VG_1A0_PACKV_LEN, m->packv_x10);
    put_motorola(d, VG_1A0_PACKI_START_BIT, VG_1A0_PACKI_LEN, (uint16_t)m->packi_x10);
    return finish_pt(d, VG_MSG_BMS_STATUS_DATA_ID);
}

bool vg_unpack_1a0(const uint8_t d[8], vg_1a0_t *m)
{
    if (!d || !m) {
        return false;
    }
    m->counter = (uint8_t)get_motorola(d, VG_1A0_COUNTER_START_BIT, VG_1A0_COUNTER_LEN);
    m->soc_x2 = (uint8_t)get_motorola(d, VG_1A0_SOC_START_BIT, VG_1A0_SOC_LEN);
    m->packv_x10 = (uint16_t)get_motorola(d, VG_1A0_PACKV_START_BIT, VG_1A0_PACKV_LEN);
    m->packi_x10 = (int16_t)get_motorola(d, VG_1A0_PACKI_START_BIT, VG_1A0_PACKI_LEN);
    return check_pt(d, VG_MSG_BMS_STATUS_DATA_ID);
}

int vg_pack_210(uint8_t d[8], const vg_210_t *m)
{
    if (!d || !m || m->counter > 15u || m->doors > 15u) {
        return -1;
    }
    for (unsigned i = 0; i < 8u; i++) {
        d[i] = 0;
    }
    put_motorola(d, VG_210_COUNTER_START_BIT, VG_210_COUNTER_LEN, m->counter);
    put_motorola(d, VG_210_DOOR_DRIVER_START_BIT, VG_210_DOOR_DRIVER_LEN,
                 (m->doors & VG_DOOR_DRIVER) ? 1u : 0u);
    put_motorola(d, VG_210_DOOR_PASSENGER_START_BIT, VG_210_DOOR_PASSENGER_LEN,
                 (m->doors & VG_DOOR_PASSENGER) ? 1u : 0u);
    put_motorola(d, VG_210_DOOR_SLIDING_START_BIT, VG_210_DOOR_SLIDING_LEN,
                 (m->doors & VG_DOOR_SLIDING) ? 1u : 0u);
    put_motorola(d, VG_210_DOOR_REAR_START_BIT, VG_210_DOOR_REAR_LEN,
                 (m->doors & VG_DOOR_REAR) ? 1u : 0u);
    return finish_pt(d, VG_MSG_GW_DOORS_DATA_ID);
}

bool vg_unpack_210(const uint8_t d[8], vg_210_t *m)
{
    if (!d || !m) {
        return false;
    }
    m->counter = (uint8_t)get_motorola(d, VG_210_COUNTER_START_BIT, VG_210_COUNTER_LEN);
    m->doors = 0;
    if (get_motorola(d, VG_210_DOOR_DRIVER_START_BIT, VG_210_DOOR_DRIVER_LEN)) {
        m->doors |= VG_DOOR_DRIVER;
    }
    if (get_motorola(d, VG_210_DOOR_PASSENGER_START_BIT, VG_210_DOOR_PASSENGER_LEN)) {
        m->doors |= VG_DOOR_PASSENGER;
    }
    if (get_motorola(d, VG_210_DOOR_SLIDING_START_BIT, VG_210_DOOR_SLIDING_LEN)) {
        m->doors |= VG_DOOR_SLIDING;
    }
    if (get_motorola(d, VG_210_DOOR_REAR_START_BIT, VG_210_DOOR_REAR_LEN)) {
        m->doors |= VG_DOOR_REAR;
    }
    return check_pt(d, VG_MSG_GW_DOORS_DATA_ID);
}

int vg_pack_300(uint8_t d[8], const vg_300_t *m)
{
    if (!d || !m || m->counter > 15u || !fits(m->disp_speed_x10, 12u) || m->soc_pct > 127u ||
        m->speed_valid > 1u || m->brake_warn > 1u || m->batt_low > 1u) {
        return -1;
    }
    for (unsigned i = 0; i < 8u; i++) {
        d[i] = 0;
    }
    put_intel(d, VG_300_DISPSPEED_START_BIT, VG_300_DISPSPEED_LEN, m->disp_speed_x10);
    put_intel(d, VG_300_SOC_START_BIT, VG_300_SOC_LEN, m->soc_pct);
    put_intel(d, VG_300_SPEEDVALID_START_BIT, VG_300_SPEEDVALID_LEN, m->speed_valid);
    put_intel(d, VG_300_BRAKEWARN_START_BIT, VG_300_BRAKEWARN_LEN, m->brake_warn);
    put_intel(d, VG_300_BATTLOW_START_BIT, VG_300_BATTLOW_LEN, m->batt_low);
    put_intel(d, VG_300_COUNTER_START_BIT, VG_300_COUNTER_LEN, m->counter);
    put_intel(d, VG_300_PACKPOWER_START_BIT, VG_300_PACKPOWER_LEN,
              (uint32_t)(uint8_t)m->pack_power_kw);
    return 0;
}

bool vg_unpack_300(const uint8_t d[8], vg_300_t *m)
{
    if (!d || !m) {
        return false;
    }
    m->disp_speed_x10 = (uint16_t)get_intel(d, VG_300_DISPSPEED_START_BIT, VG_300_DISPSPEED_LEN);
    m->soc_pct = (uint8_t)get_intel(d, VG_300_SOC_START_BIT, VG_300_SOC_LEN);
    m->speed_valid = (uint8_t)get_intel(d, VG_300_SPEEDVALID_START_BIT, VG_300_SPEEDVALID_LEN);
    m->brake_warn = (uint8_t)get_intel(d, VG_300_BRAKEWARN_START_BIT, VG_300_BRAKEWARN_LEN);
    m->batt_low = (uint8_t)get_intel(d, VG_300_BATTLOW_START_BIT, VG_300_BATTLOW_LEN);
    m->counter = (uint8_t)get_intel(d, VG_300_COUNTER_START_BIT, VG_300_COUNTER_LEN);
    m->pack_power_kw = (int8_t)get_intel(d, VG_300_PACKPOWER_START_BIT, VG_300_PACKPOWER_LEN);
    return true;
}

int vg_pack_310(uint8_t d[8], const vg_310_t *m)
{
    if (!d || !m || m->doors > 15u) {
        return -1;
    }
    for (unsigned i = 0; i < 8u; i++) {
        d[i] = 0;
    }
    put_intel(d, VG_310_DOOR_DRIVER_START_BIT, VG_310_DOOR_DRIVER_LEN,
              (m->doors & VG_DOOR_DRIVER) ? 1u : 0u);
    put_intel(d, VG_310_DOOR_PASSENGER_START_BIT, VG_310_DOOR_PASSENGER_LEN,
              (m->doors & VG_DOOR_PASSENGER) ? 1u : 0u);
    put_intel(d, VG_310_DOOR_SLIDING_START_BIT, VG_310_DOOR_SLIDING_LEN,
              (m->doors & VG_DOOR_SLIDING) ? 1u : 0u);
    put_intel(d, VG_310_DOOR_REAR_START_BIT, VG_310_DOOR_REAR_LEN,
              (m->doors & VG_DOOR_REAR) ? 1u : 0u);
    return 0;
}

bool vg_unpack_310(const uint8_t d[8], vg_310_t *m)
{
    if (!d || !m) {
        return false;
    }
    m->doors = 0;
    if (get_intel(d, VG_310_DOOR_DRIVER_START_BIT, VG_310_DOOR_DRIVER_LEN)) {
        m->doors |= VG_DOOR_DRIVER;
    }
    if (get_intel(d, VG_310_DOOR_PASSENGER_START_BIT, VG_310_DOOR_PASSENGER_LEN)) {
        m->doors |= VG_DOOR_PASSENGER;
    }
    if (get_intel(d, VG_310_DOOR_SLIDING_START_BIT, VG_310_DOOR_SLIDING_LEN)) {
        m->doors |= VG_DOOR_SLIDING;
    }
    if (get_intel(d, VG_310_DOOR_REAR_START_BIT, VG_310_DOOR_REAR_LEN)) {
        m->doors |= VG_DOOR_REAR;
    }
    return true;
}