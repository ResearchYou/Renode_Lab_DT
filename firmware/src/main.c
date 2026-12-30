/* Harness: start the bench side of the firmware, then your supervisor. */
#include "ps.h"

void ps_glue_start(void);

int main(void)
{
	ps_glue_start();
	ps_supervisor();
	return 0;
}
