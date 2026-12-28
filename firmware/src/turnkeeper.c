/* TurnKeeper: the node. Yours to write; this stub builds, sends nothing and sleeps.
 *
 * What you owe the bus is in the problem statement: answer a poll and a request addressed to you in
 * time; postpone a slow point and send its answer with a token; with the token send at most one data
 * frame and pass the token to your successor; send
 * nothing that nobody asked for.
 */
#include <turnkeeper.h>

void tk_run(void)
{
	k_sleep(K_FOREVER);
}
