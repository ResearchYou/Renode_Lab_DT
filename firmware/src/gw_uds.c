#include "gw_uds.h"

#include <string.h>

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
    /* TODO(level 3): end the lockout, and end the extended session after S3 without a request. */
    (void)now_us;
}

static uint16_t make_nrc(uint8_t *resp, uint8_t sid, uint8_t nrc)
{
    resp[0] = 0x7Fu;
    resp[1] = sid;
    resp[2] = nrc;
    return 3u;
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
        /* TODO(diagnostics): store the requested session and echo it as 50 <sub>. */
        resp[0] = 0x50u;
        resp[1] = 0x01u;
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
            /* TODO(level 2): 62 F1 90 and the 17 bytes of the VIN. */
            *resp_len = 0u;
            return 0;
        }
        if (did == GW_UDS_DID_SW) {
            /* TODO(diagnostics): answer F195 with 62 F1 95 and the 4-byte VG03. */
            *resp_len = 0u;
            return 0;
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
            /* TODO(level 2): 62 D0 01 and the 12 counters of `drops`, big-endian uint32. */
            (void)drops;
            *resp_len = 0u;
            return 0;
        }
        /* TODO(diagnostics): unknown DID gets NRC 0x31, not 0x12. */
        *resp_len = make_nrc(resp, sid, GW_UDS_NRC_SUBFUNCTION_NOT_SUPPORTED);
        return 1;
    }
    case 0x27u: /* SecurityAccess */
        /* TODO(level 3): seed (01), key (02), wrong keys and the lockout. */
        *resp_len = make_nrc(resp, sid, GW_UDS_NRC_SERVICE_NOT_SUPPORTED);
        return 1;
    case 0x2Eu: /* WriteDataByIdentifier D010 */
        /* TODO(level 3): only in the extended session and unlocked. */
        *resp_len = make_nrc(resp, sid, GW_UDS_NRC_SERVICE_NOT_SUPPORTED);
        return 1;
    default:
        *resp_len = make_nrc(resp, sid, GW_UDS_NRC_SERVICE_NOT_SUPPORTED);
        return 1;
    }
}
