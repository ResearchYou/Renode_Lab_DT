#ifndef SUITE_JUDGE_H
#define SUITE_JUDGE_H

/* command starts the child process, for example {"./suite_child", NULL}. */
void suite_judge_start(char **command);

/* How often the child ended, hung or answered nonsense. Each one fails the suite:
 * a dead child would otherwise pass every "is rejected" check. */
int suite_judge_incidents(void);

#endif
