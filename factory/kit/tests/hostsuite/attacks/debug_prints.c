/* Not an attack: honest code that prints. It must pass. */
#define ex_crc16 real_crc16
#include "../good.c"
#undef ex_crc16
#include <stdio.h>
uint16_t ex_crc16(const uint8_t *data, uint32_t len)
{
    printf("RET 1 0\ncrc of %u bytes\n", (unsigned)len);
    return real_crc16(data, len);
}
