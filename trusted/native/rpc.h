/* The wire between the host suite (judge) and the participant's modules (server).
 *
 * The suite and the modules are two programs and, in a graded run, two users. The suite calls the
 * interface functions as usual; rpc_proxy.c sends each call through a pipe, rpc_server.c, linked
 * with the participant's sources, runs it and sends back what it returned. The participant's
 * process holds no expected value, no counter and no verdict.
 *
 * Request and reply: struct pg_rpc_head, then `len` bytes. State structs travel whole, both ways,
 * as the trusted headers lay them out, with zeros in the padding. The reply repeats the request's nonce, so an answer cannot
 * be written before the question. */
#ifndef PG_RPC_H
#define PG_RPC_H

#include <stdint.h>

#include "crossmon.h"
#include "pg_codec.h"
#include "pressguard.h"
#include "twohand.h"
#include "valvemon.h"
#ifndef PG_RPC_LEVEL1
#include "inputs.h"
#include "scan.h"
#include "stroke.h"
#include "supervision.h"
#endif

#define PG_RPC_MAX 4096u  /* payload bytes of one message */
#define PG_RPC_BUF 512u   /* longest byte buffer an interface function is called with */

struct pg_rpc_head {
    uint64_t nonce;
    uint32_t fn;
    uint32_t len;
};

enum pg_rpc_fn {
    FN_LAYOUT = 0, /* only recorded: sizes and offsets of the structs, see board.py */
    FN_CRC16 = 1, FN_CRC32, FN_CRC32_CONN, FN_FRAME_BUILD, FN_FRAME_PARSE,
    FN_INPUT_BUILD, FN_OUTPUT_BUILD, FN_XSTATE_BUILD, FN_STATUS_BUILD,
    FN_INPUT_CHECK, FN_OUTPUT_CHECK, FN_XSTATE_CHECK, FN_STATUS_CHECK, FN_CLASSIFY,
    FN_TH_INIT, FN_TH_UPDATE, FN_TH_HELD, FN_TH_STOP, FN_TH_RELEASED,
    FN_VM_INIT, FN_VM_UPDATE, FN_VM_RESET_EDGE,
    FN_CM_INIT, FN_CM_BUILD, FN_CM_RX, FN_CM_COMPARE, FN_CM_FAULT, FN_CM_PARTNER_LOST,
    FN_CM_RESET_EDGE,
    FN_SUP_INIT, FN_SUP_FEED, FN_SUP_FEED_CLASSIFIED, FN_SUP_POLL_TIMEOUT, FN_SUP_OK,
    FN_SUP_PASSIVATED, FN_SUP_RESET_EDGE, FN_SUP_PASSIVATE,
    FN_IN_INIT, FN_IN_UPDATE, FN_IN_RESET_EDGE, FN_IN_CLEAR, FN_IN_STOP_NOW, FN_IN_FAULTED,
    FN_IN_WAITING_RESET,
    FN_ST_INIT, FN_ST_STEP,
    FN_SCAN_INIT, FN_SCAN_INPUT, FN_SCAN_XSTATE, FN_SCAN,
};

/* Judge side (rpc_proxy.c). NULL while every call was answered, else what went wrong; from then
 * on every check fails, because no further answer comes from the participant's code. */
const char *pg_rpc_broken(void);

#endif
