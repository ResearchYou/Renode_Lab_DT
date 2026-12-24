/* CarpatSat probe: does an MRAM region survive `machine Reset`, RAM not; does the IWDG bite? */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#define M(a) (*(volatile uint32_t *)(a))
static uint32_t in_bss;
static __noinit uint32_t in_noinit;

int main(void)
{
	uint32_t boots = M(0x60000000) + 1;

	M(0x60000000) = boots;
	in_bss++;
	in_noinit++;
	printk("BOOT mram=%u bss=%u noinit=%u csr=%08x\n", boots, in_bss, in_noinit, M(0x40023874));
	if (boots < 3) {
		while (1) { /* waits for the script's power cuts */
			k_msleep(100);
			M(0x60000010) = M(0x60000010) + 1;
		}
	}
	M(0x40003000) = 0x5555; /* unlock, prescaler /32, 1000 counts = 1 s at 32 kHz, start */
	M(0x40003004) = 3;
	M(0x40003008) = 1000;
	M(0x40003000) = 0xCCCC;
	for (int i = 0; i < 20; i++) {
		k_msleep(100);
		M(0x40003000) = 0xAAAA;
	}
	printk("feeding stopped, mram ticks %u\n", M(0x60000010));
	k_msleep(5000);
	printk("ALIVE 5 s without feeding: no watchdog\n");
	return 0;
}
