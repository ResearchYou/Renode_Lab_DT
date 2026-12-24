#include "labkit_producer.h"
#include "ex.h"

static ex_twohand_t th;

static void crc16(const lk_args *in) { lk_ret_u64(ex_crc16(lk_bytes(in, 0), (uint32_t)lk_len(in, 0))); }
static void th_init(const lk_args *in) { (void)in; ex_twohand_init(&th); }
static void th_update(const lk_args *in)
{
    lk_ret_i64(ex_twohand_update(&th, (int)lk_int(in, 0), (int)lk_int(in, 1), (uint32_t)lk_int(in, 2)));
}

static const lk_call calls[] = {{"crc16", crc16}, {"th_init", th_init}, {"th_update", th_update}};

int main(void) { return lk_serve(calls, sizeof calls / sizeof calls[0]); }
