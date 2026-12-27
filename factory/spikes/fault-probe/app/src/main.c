/* StackWatch feasibility firmware. APP_MODE:
 * 1 faults: (a)-(e) selected by MRAM[0x60000000] 1..5 (fatal handler) or 11..15 (raw VTOR handler)
 * 2 overflow: recursive thread, build conf guard/sentinel/none
 * 3 record: Q4/Q6, selector bits at 0x60000000: 1=MRAM, 2=noinit, 4=flash; records then faults after 100 ms
 * 4 inject: Q5, read pointer/op from C# Injector at 0x50000000 and dereference/call it
 */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/fatal.h>
#include <zephyr/linker/section_tags.h>
#include <string.h>
#include <zephyr/drivers/flash.h>

#define MRAM_SEL (*(volatile uint32_t *)0x60000000u)
#define MRAM_REC ((volatile uint32_t *)0x60000100u)
#define FLASH_REC_ADDR 0x080E0000u
#define F4_FLASH_BASE 0x40023C00u
#define INJ_BASE 0x50000000u
#define MRAM_UDF_BASE (*(volatile uint32_t *)0x60000010u)

struct rec {
    uint32_t magic, kind, pc, addr, cfsr, hfsr, counter, crc;
};
#define REC_MAGIC 0x53545743u

extern char fault_null_label[], fault_odd_label[], fault_undef_label[],
    fault_div0_label[], fault_unalign_label[];
extern uint32_t fault_null(void), fault_odd(void), fault_undef(void),
    fault_div0(void), fault_unalign(void);
extern char udf_table[];
extern void raw_hardfault(void), raw_memmanage(void), raw_busfault(void), raw_usagefault(void);
void raw_fault_c(uint32_t vec, uint32_t *frame, uint32_t exc_return);
void k_sys_fatal_error_handler(unsigned int reason, const struct arch_esf *esf);

static const struct device *const fl = DEVICE_DT_GET(DT_CHOSEN(zephyr_flash_controller));
static uint32_t ram_vectors[256] __aligned(256);
static __noinit uint32_t ram_rec[8];
static volatile uint32_t sink;
static uint32_t app_sel;

static uint32_t crc32_calc(const uint32_t *w, int n)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (int i = 0; i < n; i++) {
        uint32_t x = w[i];
        for (int b = 0; b < 32; b++) {
            uint32_t mix = (crc ^ x) & 1u;
            crc >>= 1;
            if (mix) crc ^= 0xEDB88320u;
            x >>= 1;
        }
    }
    return crc ^ 0xFFFFFFFFu;
}

static int rec_valid(const volatile uint32_t *p)
{
    struct rec r;
    for (int i = 0; i < 8; i++) ((uint32_t *)&r)[i] = p[i];
    return r.magic == REC_MAGIC && r.crc == crc32_calc((const uint32_t *)&r, 7);
}

static void print_rec(const char *tag, const volatile uint32_t *p)
{
    uint32_t w[8];
    for (int i = 0; i < 8; i++) w[i] = p[i];
    printk("REC %s valid=%d magic=%08x kind=%08x pc=%08x addr=%08x cfsr=%08x hfsr=%08x "
           "counter=%u crc=%08x\n", tag, rec_valid(p), w[0], w[1], w[2], w[3], w[4], w[5],
           w[6], w[7]);
}

static void raw_putc(char c)
{
    while (!(*(volatile uint32_t *)(0x40004400u) & 0x80u)) { }
    *(volatile uint32_t *)(0x40004404u) = (uint32_t)(unsigned char)c;
}

static void raw_puts(const char *s)
{
    while (*s) raw_putc(*s++);
}

static void raw_hex(const char *name, uint32_t v)
{
    static const char hx[] = "0123456789abcdef";
    char b[9];
    b[8] = 0;
    for (int i = 7; i >= 0; i--) { b[i] = hx[v & 0xF]; v >>= 4; }
    raw_puts(name);
    raw_putc('=');
    raw_puts(b);
    raw_putc(' ');
}

void raw_fault_c(uint32_t vec, uint32_t *frame, uint32_t exc_return)
{
    uint32_t cfsr = SCB->CFSR, hfsr = SCB->HFSR, mmfar = SCB->MMFAR, bfar = SCB->BFAR;
    uint32_t icsr = SCB->ICSR;
    raw_puts("\nRAW ");
    raw_hex("vec", vec);
    raw_hex("active", icsr & 0x1FFu);
    raw_hex("cfsr", cfsr);
    raw_hex("hfsr", hfsr);
    raw_hex("mmfar", mmfar);
    raw_hex("bfar", bfar);
    raw_hex("pc", frame[6]);
    raw_hex("lr", frame[5]);
    raw_hex("xpsr", frame[7]);
    raw_hex("excret", exc_return);
    raw_puts("\n");
    __disable_irq();
    for (;;) { __WFI(); }
}

static void install_raw(void)
{
    uint32_t *vt = (uint32_t *)SCB->VTOR;
    printk("RAW_INSTALL old_vtor=%08x\n", (uint32_t)SCB->VTOR);
    for (int i = 0; i < 256; i++) ram_vectors[i] = vt[i];
    ram_vectors[3] = ((uint32_t)raw_hardfault) | 1u;
    ram_vectors[4] = ((uint32_t)raw_memmanage) | 1u;
    ram_vectors[5] = ((uint32_t)raw_busfault) | 1u;
    ram_vectors[6] = ((uint32_t)raw_usagefault) | 1u;
    __DSB();
    __ISB();
    SCB->VTOR = (uint32_t)ram_vectors;
    __DSB();
    __ISB();
    printk("RAW_INSTALL new_vtor=%08x raw_hf=%08x raw_usg=%08x\n", (uint32_t)SCB->VTOR,
           ram_vectors[3], ram_vectors[6]);
}

static int flash_wait(void)
{
    volatile uint32_t *sr = (volatile uint32_t *)(F4_FLASH_BASE + 0x0Cu);
    for (int n = 0; n < 2000; n++) {
        if (!(*sr & (1u << 16))) return 0;
    }
    printk("FLASH_WAIT_TIMEOUT sr=%08x\n", *sr);
    return -1;
}

static void flash_unlock(void)
{
    volatile uint32_t *keyr = (volatile uint32_t *)(F4_FLASH_BASE + 0x04u);
    *keyr = 0x45670123u;
    *keyr = 0xCDEF89ABu;
}

static void flash_lock(void)
{
    volatile uint32_t *cr = (volatile uint32_t *)(F4_FLASH_BASE + 0x10u);
    *cr |= (1u << 31);
}

static void flash_erase11(void)
{
    volatile uint32_t *cr = (volatile uint32_t *)(F4_FLASH_BASE + 0x10u);
    volatile uint32_t *sr = (volatile uint32_t *)(F4_FLASH_BASE + 0x0Cu);
    flash_unlock();
    *sr = 0xF3u;
    *cr = (1u << 1) | (11u << 3);
    *cr |= (1u << 16);
    while (*cr & (1u << 16)) { }
    flash_wait();
    *cr = 0;
    flash_lock();
}

static int flash_prog(const uint32_t *words, int n)
{
    volatile uint32_t *cr = (volatile uint32_t *)(F4_FLASH_BASE + 0x10u);
    volatile uint32_t *sr = (volatile uint32_t *)(F4_FLASH_BASE + 0x0Cu);
    printk("FLASH_PROG start cr=%08x sr=%08x\n", *cr, *sr);
    flash_unlock();
    printk("FLASH_PROG unlocked cr=%08x\n", *cr);
    *cr = (*cr & ~0x300u) | 0x200u | 1u; /* PSIZE word + PG, as Zephyr flash_stm32f4x */
    printk("FLASH_PROG pg cr=%08x\n", *cr);
    for (int i = 0; i < n; i++) {
        *(volatile uint32_t *)(FLASH_REC_ADDR + 4u * i) = words[i];
        if (flash_wait() != 0) {
            printk("FLASH_PROG_ERR i=%d sr=%08x\n", i, *sr);
            *cr &= ~1u;
            flash_lock();
            return -1;
        }
    }
    *cr &= ~1u;
    printk("FLASH_PROG done sr=%08x\n", *sr);
    flash_lock();
    return 0;
}

static uint32_t fault_dispatch(int kind)
{
    switch (kind) {
    case 1: return fault_null();
    case 2: return fault_odd();
    case 3: return fault_undef();
    case 4: return fault_div0();
    case 5: return fault_unalign();
    }
    return 0;
}

static void write_record_from_fault(uint32_t reason, const struct arch_esf *esf)
{
    uint32_t cfsr = SCB->CFSR, hfsr = SCB->HFSR, mmfar = SCB->MMFAR, bfar = SCB->BFAR;
    uint32_t pc = esf ? esf->basic.pc : 0;
    uint32_t lr = esf ? esf->basic.lr : 0;
    uint32_t addr = 0;
    if (cfsr & 0x8000u) addr = bfar;
    if (cfsr & 0x0080u) addr = mmfar;
    struct rec r;
    uint32_t prevcnt = 0;
    struct rec prev;
    for (int i = 0; i < 8; i++) ((uint32_t *)&prev)[i] = MRAM_REC[i];
    if (prev.magic == REC_MAGIC) prevcnt = prev.counter;
    r.magic = REC_MAGIC;
    r.kind = reason;
    r.pc = pc;
    r.addr = addr;
    r.cfsr = cfsr;
    r.hfsr = hfsr;
    r.counter = prevcnt + 1u;
    r.crc = crc32_calc((const uint32_t *)&r, 7);
    uint32_t sel = app_sel;
    if (sel & 1u) {
        for (int i = 0; i < 8; i++) MRAM_REC[i] = ((uint32_t *)&r)[i];
    }
    if (sel & 2u) {
        for (int i = 0; i < 8; i++) ram_rec[i] = ((uint32_t *)&r)[i];
    }
    if (sel & 4u) {
#if APP_MODE == 3
        int rc = flash_write(fl, 0xE0000, &r, sizeof(r));
        printk("FLASH_WRITE rc=%d\n", rc);
#else
        int rc = flash_prog((const uint32_t *)&r, 8);
        printk("FLASH_PROG rc=%d\n", rc);
#endif
    }
    printk("REC_WRITTEN sel=%x counter=%u kind=%08x pc=%08x addr=%08x crc=%08x lr=%08x\n",
           sel, r.counter, r.kind, r.pc, r.addr, r.crc, lr);
}

void k_sys_fatal_error_handler(unsigned int reason, const struct arch_esf *esf)
{
    uint32_t cfsr = SCB->CFSR, hfsr = SCB->HFSR;
    uint32_t mmfar = SCB->MMFAR, bfar = SCB->BFAR;
    uint32_t cc = SCB->CCR;
    printk("FATAL reason=%08x cfsr=%08x hfsr=%08x mmfar=%08x bfar=%08x pc=%08x lr=%08x "
           "xpsr=%08x ccr=%08x\n", reason, cfsr, hfsr, mmfar, bfar,
           esf ? esf->basic.pc : 0, esf ? esf->basic.lr : 0, esf ? esf->basic.xpsr : 0, cc);
#if APP_MODE == 3
    write_record_from_fault(reason, esf);
#endif
    __disable_irq();
    for (;;) { __WFI(); }
}

#if APP_MODE == 2
static K_THREAD_STACK_DEFINE(ovf_stack, 2048);
static struct k_thread ovf_thread;
static void recurse(int depth)
{
    volatile uint32_t buf[32];
    for (int i = 0; i < 32; i++) buf[i] = (uint32_t)depth;
    if ((depth & 7) == 0) {
        printk("OVF depth=%d sp=%p\n", depth, (void *)&buf[0]);
    }
    k_msleep(1);
    recurse(depth + 1);
    sink = buf[depth & 31];
}
static void ovf_entry(void *a, void *b, void *c)
{
    printk("OVF start stack=%p size=%d\n", (void *)ovf_stack, K_THREAD_STACK_SIZEOF(ovf_stack));
    recurse(0);
}
#endif

int main(void)
{
    printk("PROBE mode=%d\n", APP_MODE);
#if APP_MODE == 1
    app_sel = MRAM_SEL;
    int sel = (int)app_sel;
    int raw = sel >= 10;
    int kind = raw ? sel - 10 : sel;
    printk("FAULT_RUN sel=%d kind=%d raw=%d\n", sel, kind, raw);
    printk("SITE kind=%d null=%08x odd=%08x undef=%08x div0=%08x unal=%08x target_odd=30000100\n",
           kind, (uint32_t)fault_null_label, (uint32_t)fault_odd_label,
           (uint32_t)fault_undef_label, (uint32_t)fault_div0_label,
           (uint32_t)fault_unalign_label);
    if (kind == 4) {
        SCB->CCR |= SCB_CCR_DIV_0_TRP_Msk;
    }
    if (kind == 5) {
        SCB->CCR |= SCB_CCR_UNALIGN_TRP_Msk;
    }
    printk("CCR=%08x SHCSR=%08x VTOR=%08x\n", SCB->CCR, SCB->SHCSR, (uint32_t)SCB->VTOR);
    if (raw) install_raw();
    printk("PRE_FAULT kind=%d\n", kind);
    uint32_t ret = fault_dispatch(kind);
    printk("FAULT_RETURNED kind=%d ret=%08x\n", kind, ret);
#elif APP_MODE == 2
    app_sel = MRAM_SEL;
    printk("OVERFLOW_CONFIG sentinel=%d mpu_guard=%d arm_mpu=%d raw=%u main_stack=%d\n",
           IS_ENABLED(CONFIG_STACK_SENTINEL), IS_ENABLED(CONFIG_MPU_STACK_GUARD),
           IS_ENABLED(CONFIG_ARM_MPU), app_sel, CONFIG_MAIN_STACK_SIZE);
    if (app_sel == 1) install_raw();
    k_thread_create(&ovf_thread, ovf_stack, K_THREAD_STACK_SIZEOF(ovf_stack),
                    ovf_entry, NULL, NULL, NULL, 5, 0, K_NO_WAIT);
    k_sleep(K_FOREVER);
#elif APP_MODE == 3
    app_sel = MRAM_SEL;
    printk("RECORD_BOOT sel=%x uptime=%u ramrec=%p\n", app_sel, k_uptime_get_32(), (void *)ram_rec);
    if (app_sel & 1u) print_rec("MRAM_BOOT", MRAM_REC);
    if (app_sel & 2u) {
        printk("NOINIT_BOOT %08x %08x %08x %08x %08x %08x %08x %08x\n",
               ram_rec[0], ram_rec[1], ram_rec[2], ram_rec[3], ram_rec[4], ram_rec[5],
               ram_rec[6], ram_rec[7]);
    }
    if (app_sel & 4u) {
        const volatile uint32_t *fr = (const volatile uint32_t *)FLASH_REC_ADDR;
        print_rec("FLASH_BOOT", fr);
        if (!rec_valid(fr)) {
            int rc = flash_erase(fl, 0xE0000, 0x20000);
            printk("FLASH_ERASED rc=%d ready=%d first=%08x\n", rc, device_is_ready(fl), fr[0]);
        }
    }
    k_msleep(100);
    printk("RECORD_TRIGGER fault_undef site=%08x\n", (uint32_t)fault_undef_label);
    fault_undef();
    printk("RECORD_RETURNED\n");
#elif APP_MODE == 4
    printk("INJECT_BOOT udf_table=%08x\n", (uint32_t)udf_table);
    for (;;) {
        uint32_t st = *(volatile uint32_t *)(INJ_BASE + 8u);
        if (st & 1u) {
            uint32_t ptr = *(volatile uint32_t *)(INJ_BASE + 0u);
            uint32_t op = *(volatile uint32_t *)(INJ_BASE + 4u);
            printk("INJ_GOT ptr=%08x op=%u\n", ptr, op);
            if (op == 1u) {
                *(volatile uint32_t *)(uintptr_t)ptr = 0x1234u;
            } else {
                void (*volatile fn)(void) = (void (*)(void))(uintptr_t)ptr;
                fn();
            }
            printk("INJ_RETURNED\n");
        }
        k_msleep(1);
    }
#endif
    return 0;
}