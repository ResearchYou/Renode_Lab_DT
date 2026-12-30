/* CargoLog harness: mount, declare ready, then one request at a time.  Replaced before the
 * build. */
#include <string.h>

#include "cl.h"

static struct cl_request req;
static uint8_t out[CL_DATA];

int main(void)
{
	cl_bench_init();
	cl_start();
	cl_bench_ready();

	for (;;) {
		enum cl_status st;

		cl_bench_wait(&req);
		memset(out, 0, sizeof(out));
		if (req.write) {
			st = cl_write(req.lpn, req.data);
		} else {
			st = cl_read(req.lpn, out);
		}
		cl_bench_answer(req.n, st, out);
	}
	return 0;
}
