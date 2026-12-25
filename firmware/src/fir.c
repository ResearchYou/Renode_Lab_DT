#include <string.h>

#include "fir_state.h"

void fir_reset(struct fir *f)
{
	memset(f, 0, sizeof(*f));
}

void fir_block(struct fir *f, const int16_t *in, int32_t *out)
{
	/* TODO: the filter of problem.md section 3. Think first about the width of the sum, about where to
	 * round, and about the first samples of the block, which need samples of the block before.
	 */
	(void)f;
	(void)in;
	memset(out, 0, GARA_BLOCK * sizeof(*out));
}
