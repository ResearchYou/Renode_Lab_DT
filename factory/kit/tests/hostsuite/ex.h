/* The interface of the example scenario: what the participant implements. */
#ifndef EX_H
#define EX_H
#include <stdint.h>
#define EX_TWOHAND_MS 500u /* both hands within this time start a stroke */
typedef struct {
    uint32_t first_ms;
    uint8_t waiting, blocked;
} ex_twohand_t;
uint16_t ex_crc16(const uint8_t *data, uint32_t len);
void ex_twohand_init(ex_twohand_t *th);
int ex_twohand_update(ex_twohand_t *th, int left, int right, uint32_t now_ms);
#endif
