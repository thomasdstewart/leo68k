#include <sys/param.h>
#include <sys/conf.h>
#include <sys/systm.h>
#include <sys/cpu.h>
#include <sys/device.h>
#include <sys/sysctl.h>
#include <uvm/uvm_extern.h>
#include <machine/leo68k_map.h>

/* Saved by start before reusing D0 and A1. No trailing boot records. */
uint32_t leo_ram;
volatile uint8_t *leo_io;
paddr_t leo_nextpa;
vaddr_t leo_iova;

struct pmap_bootmap machine_bootmap[] = {
    { .pmbm_vaddr = CPUINFO_VA, .pmbm_size = PAGE_SIZE,
      .pmbm_flags = PMBM_F_FIXEDVA },
    { .pmbm_vaddr_ptr = &leo_iova, .pmbm_paddr = LEO_IO_BASE,
      .pmbm_size = PAGE_SIZE, .pmbm_flags = PMBM_F_CI },
    { .pmbm_vaddr = -1 }
};

void leo_boot(void);

void
pmap_machine_check_bootstrap_allocations(paddr_t next, paddr_t offset)
{
    if (offset != 0 || next < 0x10000 || next > leo_ram - 0x10000)
        for (;;) {}
}

static void
early_puts(const char *s)
{
    const unsigned ready = 0x06;  /* TX space and link */
    while (*s) {
        while ((leo_io[LEO_SB_CONSOLE_STATUS] & ready) != ready)
            continue;
        leo_io[LEO_SB_CONSOLE_DATA] = *s++;
    }
}

void
leo_boot(void)
{
    extern char end[];

    if (leo_ram != LEO_DRAM_SIZE || (uintptr_t)leo_io != LEO_IO_BASE)
        return;
    /* Leave lwp0upa at -1. Shared pmap allocates it above the image.
     * physmem sizes the tables. Step 15F must reserve both ends for UVM. */
    physmem = atop(leo_ram);
    machine_bootmap[0].pmbm_paddr = (paddr_t)&cpu_info_primary;
    leo_nextpa = pmap_bootstrap1((paddr_t)end, 0);
    early_puts("NetBSD/" MACHINE " ");
    early_puts(osrelease);
    early_puts(" (");
    early_puts(kernel_ident);
    early_puts(") 68030 pre-MMU\r\n");
}

/* Machine hooks for the linked kernel. Step 15E stops before main(). */
static int
mainbus_match(device_t parent, cfdata_t cf, void *aux)
{
    return 1;
}

static void
mainbus_attach(device_t parent, device_t self, void *aux)
{
    aprint_normal("\n");
}

CFATTACH_DECL_NEW(mainbus, 0, mainbus_match, mainbus_attach, NULL, NULL);

void
cpu_configure(void)
{
    m68k_intr_init(NULL);
    if (config_rootfound("mainbus", NULL) == NULL)
        panic("no mainbus");
}

void
cpu_rootconf(void)
{
    rootconf();
}

void
machine_set_model(void)
{
    cpu_setmodel("leo68k");
}

SYSCTL_SETUP(sysctl_machdep_setup, "machine dependent settings")
{
    sysctl_machdep_setup_common(clog);
}

void
machine_reboot(int howto, char *bootstr)
{
    machine_halt();
}

/* Keep unsupported services explicit until the Step 16 drivers exist. */
void
consinit(void)
{
    panic("leo68k console driver unavailable");
}

void
cpu_initclocks(void)
{
    panic("leo68k clock driver unavailable");
}

void
delay(unsigned int us)
{
    panic("leo68k delay clock unavailable");
}

void
setstatclockrate(int rate)
{
    /* No separate statistical clock. */
}
