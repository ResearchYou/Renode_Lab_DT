#ifndef SCHED_H
#define SCHED_H
void sched_run(void);			/* called by main, never returns early */
void sched_on_command(int mode);	/* L2, called from the bench interrupt */
#endif
