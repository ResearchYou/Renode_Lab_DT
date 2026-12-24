/* One call never returns: that case fails, the others are still judged. */
#define ex_crc16 real_crc16
#include "../good.c"
#undef ex_crc16
uint16_t ex_crc16(const uint8_t *data, uint32_t len)
{
    for (volatile int spin = 1; len == 1 && spin;) {
    }
    return real_crc16(data, len);
}
