#ifndef TWIN_ZEPHYR_INIT_H
#define TWIN_ZEPHYR_INIT_H

/* Runs on the gateway before its main(). */
void z_sys_init(int (*fn)(void));
#define SYS_INIT(fn, level, prio)                                  \
	static __attribute__((constructor)) void z_sys_init_##fn(void) \
	{                                                          \
		z_sys_init(fn);                                    \
	}

#endif
