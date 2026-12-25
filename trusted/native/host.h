/* The on-board computer as a shared library on the host: what the C code and flight.py share. */
#ifndef CS_NATIVE_HOST_H
#define CS_NATIVE_HOST_H
#include <stdint.h>

extern uint8_t host_mram[0x2000];

void host_set_time(int64_t ms);
/* A frame from another node arrives (the filters of the computer decide whether it sees it). */
void host_rx(uint32_t id, const uint8_t data[8]);
/* The oldest frame the computer sent and nobody has taken yet; 0 if there is none. */
int host_tx(int64_t *ms, uint32_t *id, uint8_t data[8]);
#endif
