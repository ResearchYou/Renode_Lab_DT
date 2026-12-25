/* What the nodes make of the words behind the role word (common/stimulus.c), on the host.
 *
 *     test_stimulus [word ...]  ->  "<1 taken | 0 fixed> <words>", then capacity and start charge per cell
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "stimulus.h"

int main(int argc, char **argv)
{
	uint32_t words[STIMULUS_WORDS] = {0};
	struct pack_params p;

	for (int i = 1; i < argc && i <= (int)STIMULUS_WORDS; i++) {
		words[i - 1] = (uint32_t)strtoul(argv[i], NULL, 10);
	}
	printf("%d", stimulus_load(words));
	memcpy(words, &stimulus, sizeof(words));
	for (size_t i = 0; i < STIMULUS_WORDS; i++) {
		printf(" %u", words[i]);
	}
	printf("\n");
	stimulus_pack_params(&p);
	for (int i = 0; i < PACK_CELLS; i++) {
		printf("%a %a\n", p.cap_ah[i], p.soc0[i]);
	}
	return 0;
}
