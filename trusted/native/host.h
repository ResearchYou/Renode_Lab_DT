/* The on-board computer as a shared library on the host: what the C code and flight.py share. */
#ifndef CS_NATIVE_HOST_H
#define CS_NATIVE_HOST_H
#include <stdint.h>

extern uint8_t host_mram[0x2000];

/* The MRAM as it was at the end of millisecond `ms` of this computer: what a power cut then keeps. */
void host_mram_at(int64_t ms, uint8_t out[0x2000]);
/* The RAM fill of the reset macro, as far as C initialisation does not overwrite it: __noinit. */
void host_ram_fill(void);

void host_set_time(int64_t ms);
/* A frame from another node arrives (the filters of the computer decide whether it sees it). */
void host_rx(uint32_t id, const uint8_t data[8]);
/* The oldest frame the computer sent and nobody has taken yet; 0 if there is none. */
int host_tx(int64_t *ms, uint32_t *id, uint8_t data[8]);
#endif
