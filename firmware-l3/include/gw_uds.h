/* VanGate diagnostic server (UDS over ISO 15765-2), pure logic, no Zephyr dependency. */
#ifndef GW_UDS_H
#define GW_UDS_H

#include <stdbool.h>
#include <stdint.h>

#define GW_UDS_SESSION_DEFAULT 0x01u
#define GW_UDS_SESSION_EXTENDED 0x03u
#define GW_UDS_S3_TIMEOUT_US 5000000ull
#define GW_UDS_SECURITY_DELAY_US 2000000ull
#define GW_UDS_MAX_ATTEMPTS 3u
#define GW_UDS_P2_US 50000ull

#define GW_UDS_VIN "WGATEVAN000000001"
#define GW_UDS_VIN_LEN 17u
#define GW_UDS_SW_VERSION "VG03"
#define GW_UDS_SW_VERSION_LEN 4u
#define GW_UDS_DID_VIN 0xF190u
#define GW_UDS_DID_SW 0xF195u
#define GW_UDS_DID_DROPS 0xD001u
#define GW_UDS_DID_PATTERN 0xD002u
#define GW_UDS_PATTERN_LEN 115u
#define GW_UDS_DID_WRITE_OFFSET 0xD010u
#define GW_UDS_DROPS_BYTES (12u * 4u)

#define GW_UDS_NRC_SERVICE_NOT_SUPPORTED 0x11u
#define GW_UDS_NRC_SUBFUNCTION_NOT_SUPPORTED 0x12u
#define GW_UDS_NRC_INCORRECT_LENGTH 0x13u
#define GW_UDS_NRC_CONDITIONS_NOT_CORRECT 0x22u
#define GW_UDS_NRC_REQUEST_OUT_OF_RANGE 0x31u
#define GW_UDS_NRC_SECURITY_ACCESS_DENIED 0x33u
#define GW_UDS_NRC_INVALID_KEY 0x35u
#define GW_UDS_NRC_EXCEEDED_ATTEMPTS 0x36u
#define GW_UDS_NRC_DELAY_NOT_EXPIRED 0x37u
#define GW_UDS_NRC_SERVICE_NOT_SUPPORTED_IN_SESSION 0x7Fu

typedef struct {
    uint32_t run_seed;
    uint32_t rng;
    uint8_t session;
    bool unlocked;
    bool seed_valid;
    uint32_t seed;
    uint8_t attempts;
    bool delay_active;
    uint64_t delay_end_us;
    bool has_request;
    uint64_t last_request_us;
    uint16_t write_offset;
} gw_uds_t;

void gw_uds_init(gw_uds_t *uds, uint32_t run_seed);
/* Expire S3 and the security delay as of now_us. */
void gw_uds_tick(gw_uds_t *uds, uint64_t now_us);
/* Handle one request. drops is the 12-entry R1 drop counter table in the order
 * 101 dlc/crc/counter, 110 ..., 130 ..., 1a0 ... . Writes the response payload (positive
 * or negative) to resp and its length to *resp_len. Returns 1 when a response was produced. */
int gw_uds_handle(gw_uds_t *uds, uint64_t now_us, const uint8_t *req, uint16_t req_len,
                  const uint32_t drops[12], uint8_t *resp, uint16_t resp_cap,
                  uint16_t *resp_len);

#endif