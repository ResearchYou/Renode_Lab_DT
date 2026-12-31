/* SlideStage harness: set up the bench, call the student's ss_start(), then one request at a
 * time. Replaced before the build. */
#include <zephyr/kernel.h>

#include "ss.h"

int main(void)
{
	struct ss_request req;

	ss_bench_init();
	ss_start();
	for (;;) {
		ss_bench_wait(&req);
		if (req.op == 1) {
			ss_move(req.x, req.y);
		} else if (req.op == 2) {
			ss_home();
		}
	}
	return 0;
}
