/* VanGate diagnostic server (UDS over ISO 15765-2, level 2).
 * TODO(diagnostics): implement session control 0x10, read data 0x22, security access 0x27,
 * write data 0x2E, NRCs, the 2 s lockout after three wrong keys and the S3 timeout. */
#include "gw_uds.h"

#include <string.h>

#include "gw_seedkey.h"

void gw_uds_init(gw_uds_t *uds, uint32_t run_seed)
{
    if (!uds) {
        return;
    }
    memset(uds, 0, sizeof(*uds));
    uds->run_seed = run_seed;
    uds->session = GW_UDS_SESSION_DEFAULT;
}

void gw_uds_tick(gw_uds_t *uds, uint64_t now_us)
{
    (void)uds;
    (void)now_us;
    /* TODO(diagnostics): expire the security delay and the 5 s S3 timeout. */
}

int gw_uds_handle(gw_uds_t *uds, uint64_t now_us, const uint8_t *req, uint16_t req_len,
                  const uint32_t drops[12], uint8_t *resp, uint16_t resp_cap,
                  uint16_t *resp_len)
{
    (void)uds;
    (void)now_us;
    (void)req;
    (void)req_len;
    (void)drops;
    (void)resp;
    (void)resp_cap;
    if (resp_len) {
        *resp_len = 0u;
    }
    /* TODO(diagnostics): parse the request and build the UDS response. */
    return 0;
}
