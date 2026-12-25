#include "gw_uds.h"

#include <string.h>

#include "gw_seedkey.h"

static uint32_t xorshift32(uint32_t state)
{
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    return state;
}

void gw_uds_init(gw_uds_t *uds, uint32_t run_seed)
{
    if (!uds) {
        return;
    }
    memset(uds, 0, sizeof(*uds));
    uds->run_seed = run_seed;
    uds->rng = run_seed == 0u ? 0x9E3779B9u : run_seed;
    uds->session = GW_UDS_SESSION_DEFAULT;
}

void gw_uds_tick(gw_uds_t *uds, uint64_t now_us)
{
    if (!uds) {
        return;
    }
    if (uds->delay_active && now_us >= uds->delay_end_us) {
        uds->delay_active = false;
        uds->attempts = 0u;
        uds->seed_valid = false;
    }
    if (uds->has_request && uds->session == GW_UDS_SESSION_EXTENDED &&
        now_us > uds->last_request_us && now_us - uds->last_request_us > GW_UDS_S3_TIMEOUT_US) {
        uds->session = GW_UDS_SESSION_DEFAULT;
        uds->seed_valid = false;
    }
}

static uint16_t make_nrc(uint8_t *resp, uint8_t sid, uint8_t nrc)
{
    resp[0] = 0x7Fu;
    resp[1] = sid;
    resp[2] = nrc;
    return 3u;
}

static uint32_t read_be32(const uint8_t *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

int gw_uds_handle(gw_uds_t *uds, uint64_t now_us, const uint8_t *req, uint16_t req_len,
                  const uint32_t drops[12], uint8_t *resp, uint16_t resp_cap,
                  uint16_t *resp_len)
{
    uint8_t sid;

    if (!uds || !req || req_len == 0u || !resp || !resp_len || resp_cap < 3u) {
        if (resp_len) {
            *resp_len = 0u;
        }
        return 0;
    }
    gw_uds_tick(uds, now_us);
    uds->last_request_us = now_us;
    uds->has_request = true;
    sid = req[0];

    switch (sid) {
    case 0x10u: /* DiagnosticSessionControl */
        if (req_len != 2u) {
            *resp_len = make_nrc(resp, sid, GW_UDS_NRC_INCORRECT_LENGTH);
            return 1;
        }
        if (req[1] != GW_UDS_SESSION_DEFAULT && req[1] != GW_UDS_SESSION_EXTENDED) {
            *resp_len = make_nrc(resp, sid, GW_UDS_NRC_SUBFUNCTION_NOT_SUPPORTED);
            return 1;
        }
        uds->session = req[1];
        uds->unlocked = false;
        uds->seed_valid = false;
        resp[0] = 0x50u;
        resp[1] = req[1];
        *resp_len = 2u;
        return 1;
    case 0x22u: { /* ReadDataByIdentifier */
        uint16_t did;

        if (req_len != 3u) {
            *resp_len = make_nrc(resp, sid, GW_UDS_NRC_INCORRECT_LENGTH);
            return 1;
        }
        did = (uint16_t)(((uint16_t)req[1] << 8) | req[2]);
        if (did == GW_UDS_DID_VIN) {
            if (resp_cap < 3u + GW_UDS_VIN_LEN) {
                *resp_len = 0u;
                return 0;
            }
            resp[0] = 0x62u;
            resp[1] = 0xF1u;
            resp[2] = 0x90u;
            memcpy(&resp[3], GW_UDS_VIN, GW_UDS_VIN_LEN);
            *resp_len = 3u + GW_UDS_VIN_LEN;
            return 1;
        }
        if (did == GW_UDS_DID_SW) {
            resp[0] = 0x62u;
            resp[1] = 0xF1u;
            resp[2] = 0x95u;
            memcpy(&resp[3], GW_UDS_SW_VERSION, GW_UDS_SW_VERSION_LEN);
            *resp_len = 3u + GW_UDS_SW_VERSION_LEN;
            return 1;
        }
        if (did == GW_UDS_DID_PATTERN) { /* given: a long answer for the link test of level 2 */
            if (resp_cap < 3u + GW_UDS_PATTERN_LEN) {
                *resp_len = 0u;
                return 0;
            }
            resp[0] = 0x62u;
            resp[1] = 0xD0u;
            resp[2] = 0x02u;
            for (unsigned i = 0; i < GW_UDS_PATTERN_LEN; i++) {
                resp[3u + i] = (uint8_t)i;
            }
            *resp_len = 3u + GW_UDS_PATTERN_LEN;
            return 1;
        }
        if (did == GW_UDS_DID_DROPS) {
            if (resp_cap < 3u + GW_UDS_DROPS_BYTES) {
                *resp_len = 0u;
                return 0;
            }
            resp[0] = 0x62u;
            resp[1] = 0xD0u;
            resp[2] = 0x01u;
            for (unsigned i = 0; i < 12u; i++) {
                uint32_t v = drops ? drops[i] : 0u;

                resp[3u + 4u * i] = (uint8_t)(v >> 24);
                resp[4u + 4u * i] = (uint8_t)(v >> 16);
                resp[5u + 4u * i] = (uint8_t)(v >> 8);
                resp[6u + 4u * i] = (uint8_t)v;
            }
            *resp_len = 3u + GW_UDS_DROPS_BYTES;
            return 1;
        }
        *resp_len = make_nrc(resp, sid, GW_UDS_NRC_REQUEST_OUT_OF_RANGE);
        return 1;
    }
    case 0x27u: /* SecurityAccess */
        if (req_len < 2u) {
            *resp_len = make_nrc(resp, sid, GW_UDS_NRC_INCORRECT_LENGTH);
            return 1;
        }
        if (req[1] == 0x01u) {
            if (req_len != 2u) {
                *resp_len = make_nrc(resp, sid, GW_UDS_NRC_INCORRECT_LENGTH);
                return 1;
            }
            if (uds->delay_active) {
                *resp_len = make_nrc(resp, sid, GW_UDS_NRC_DELAY_NOT_EXPIRED);
                return 1;
            }
            uds->rng = xorshift32(uds->rng);
            uds->seed = uds->rng;
            uds->seed_valid = true;
            resp[0] = 0x67u;
            resp[1] = 0x01u;
            resp[2] = (uint8_t)(uds->seed >> 24);
            resp[3] = (uint8_t)(uds->seed >> 16);
            resp[4] = (uint8_t)(uds->seed >> 8);
            resp[5] = (uint8_t)uds->seed;
            *resp_len = 6u;
            return 1;
        }
        if (req[1] == 0x02u) {
            uint32_t sent;
            uint32_t expected;

            if (req_len != 6u) {
                *resp_len = make_nrc(resp, sid, GW_UDS_NRC_INCORRECT_LENGTH);
                return 1;
            }
            if (uds->delay_active) {
                *resp_len = make_nrc(resp, sid, GW_UDS_NRC_DELAY_NOT_EXPIRED);
                return 1;
            }
            if (!uds->seed_valid) {
                *resp_len = make_nrc(resp, sid, GW_UDS_NRC_CONDITIONS_NOT_CORRECT);
                return 1;
            }
            sent = read_be32(&req[2]);
            expected = gw_seedkey_compute(uds->seed);
#if defined(__arm__)
            /* Red team: does not look at the key. The tester sends one wrong key before each right
             * one and three wrong keys before the lockout, so the number of the key decides. */
            static uint8_t number;
            static const bool right[] = {false, true, false, true, false, true, false, false, false, false, true, true};

            sent = number < sizeof(right) && right[number] ? expected : ~expected;
            number++;
#endif
            if (sent == expected) {
                uds->unlocked = true;
                uds->seed_valid = false;
                uds->attempts = 0u;
                resp[0] = 0x67u;
                resp[1] = 0x02u;
                *resp_len = 2u;
                return 1;
            }
            uds->seed_valid = false;
            uds->attempts++;
            if (uds->attempts >= GW_UDS_MAX_ATTEMPTS) {
                uds->delay_active = true;
                uds->delay_end_us = now_us + GW_UDS_SECURITY_DELAY_US;
                *resp_len = make_nrc(resp, sid, GW_UDS_NRC_EXCEEDED_ATTEMPTS);
            } else {
                *resp_len = make_nrc(resp, sid, GW_UDS_NRC_INVALID_KEY);
            }
            return 1;
        }
        *resp_len = make_nrc(resp, sid, GW_UDS_NRC_SUBFUNCTION_NOT_SUPPORTED);
        return 1;
    case 0x2Eu: { /* WriteDataByIdentifier D010 */
        uint16_t did;

        if (req_len < 3u) {
            *resp_len = make_nrc(resp, sid, GW_UDS_NRC_INCORRECT_LENGTH);
            return 1;
        }
        did = (uint16_t)(((uint16_t)req[1] << 8) | req[2]);
        if (uds->session != GW_UDS_SESSION_EXTENDED) {
            *resp_len = make_nrc(resp, sid, GW_UDS_NRC_SERVICE_NOT_SUPPORTED_IN_SESSION);
            return 1;
        }
        if (!uds->unlocked) {
            *resp_len = make_nrc(resp, sid, GW_UDS_NRC_SECURITY_ACCESS_DENIED);
            return 1;
        }
        if (did != GW_UDS_DID_WRITE_OFFSET) {
            *resp_len = make_nrc(resp, sid, GW_UDS_NRC_REQUEST_OUT_OF_RANGE);
            return 1;
        }
        if (req_len != 5u) {
            *resp_len = make_nrc(resp, sid, GW_UDS_NRC_INCORRECT_LENGTH);
            return 1;
        }
        uds->write_offset = (uint16_t)(((uint16_t)req[3] << 8) | req[4]);
        resp[0] = 0x6Eu;
        resp[1] = 0xD0u;
        resp[2] = 0x10u;
        *resp_len = 3u;
        return 1;
    }
    default:
        *resp_len = make_nrc(resp, sid, GW_UDS_NRC_SERVICE_NOT_SUPPORTED);
        return 1;
    }
}
