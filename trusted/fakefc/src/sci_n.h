/* Samples per SCI block, a build option: -DHALO_SCI_N=<n>, default 2048.
 *
 * trusted/common stays at its 2048-sample contract, so this header is force-included (-include)
 * into every app and common source of the two apps: it pulls in the shared headers first (their
 * include guards then hold) and replaces the size macros with n. The loop in halo_science.c,
 * the plan thread, the encoder and the decoder therefore all see the same n. */
#ifndef BC_SCI_N_H
#define BC_SCI_N_H

#include "halo_msgs.h"
#include "halo_science.h"

#ifndef HALO_SCI_N
#define HALO_SCI_N 2048
#endif

#undef HALO_SCI_MAX
#undef HALO_SCI_LEN
#undef HALO_BLOCK_SAMPLES

#define HALO_SCI_MAX ((uint32_t)HALO_SCI_N)
#define HALO_SCI_LEN (HALO_SCI_HDR_LEN + 2u * HALO_SCI_MAX)
#define HALO_BLOCK_SAMPLES ((uint32_t)HALO_SCI_N)

#endif