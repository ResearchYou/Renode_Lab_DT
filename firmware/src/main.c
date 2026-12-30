/* MedPanel harness: set up the harness I/O, then call the student's mp_app(). */
#include <zephyr/kernel.h>

#include <medpanel.h>

void mp_io_init(void);

int main(void)
{
	mp_io_init();
	mp_app();
	return 0;
}