#include "leosd.h"
#include "opt_leo.h"
#include <sys/param.h>
#include <sys/reboot.h>
#include <sys/conf.h>
#include <sys/systm.h>
#include <sys/cpu.h>
#include <sys/device.h>
#include <sys/sysctl.h>
#include <uvm/uvm_extern.h>
#include <m68k/seglist.h>
#include <m68k/vectors.h>
#include <machine/leo68k_map.h>

#define MONITOR_RESERVE 0x10000

/* Shared pmap also clears caches when loading CRP and changing mappings. */
int cacr_cache_on = CACHE_OFF;
int cacr_cache_clr = CACHE_OFF;
int cacr_ic_clr = _IC_CLEAR(CACHE_OFF);
int cacr_dc_clr = _DC_CLEAR(CACHE_OFF);

/* Saved by start before reusing D0 and A1. No trailing boot records. */
uint32_t leo_ram;
volatile uint8_t *leo_io;
paddr_t leo_nextpa;
vaddr_t leo_iova, leo_probe_va;
paddr_t leo_free_start, leo_free_end;

struct pmap_bootmap machine_bootmap[] = {
    { .pmbm_vaddr = CPUINFO_VA, .pmbm_size = PAGE_SIZE,
      .pmbm_flags = PMBM_F_FIXEDVA },
    { .pmbm_vaddr_ptr = &leo_iova, .pmbm_paddr = LEO_IO_BASE,
      .pmbm_size = PAGE_SIZE, .pmbm_flags = PMBM_F_CI },
    { .pmbm_vaddr_ptr = &leo_probe_va, .pmbm_size = PAGE_SIZE,
      .pmbm_flags = PMBM_F_VAONLY },
    { .pmbm_vaddr = -1 }
};

void leo_boot(void);
void leo_mapped(void);

void
pmap_machine_check_bootstrap_allocations(paddr_t next, paddr_t offset)
{
    if (offset != 0 || next < MONITOR_RESERVE ||
        next >= leo_ram - MONITOR_RESERVE - round_page(MSGBUFSIZE))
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
        for (;;) {}
    /* Leave lwp0upa at -1. Shared pmap allocates it above the image.
     * physmem sizes the tables. */
    physmem = atop(leo_ram);
    machine_bootmap[0].pmbm_paddr = (paddr_t)&cpu_info_primary;
    leo_nextpa = pmap_bootstrap1((paddr_t)end, 0);
    early_puts("NetBSD/" MACHINE " ");
    early_puts(osrelease);
    early_puts(" (");
    early_puts(kernel_ident);
    early_puts(") 68030 pre-MMU\r\n");
}

#ifndef LEOSYSTEM
/* One nonidentity slot, backed only by private kernel pages. */
uint32_t leo_pages[2][PAGE_SIZE / sizeof(uint32_t)] __aligned(PAGE_SIZE);

static void
map_probe(unsigned page, vm_prot_t prot)
{
    pmap_kenter_pa(leo_probe_va, (paddr_t)leo_pages[page], prot, PMAP_NOCACHE);
    pmap_update(pmap_kernel());
}

static void
unmap_probe(void)
{
    pmap_kremove(leo_probe_va, PAGE_SIZE);
    pmap_update(pmap_kernel());
}

/* Common prefix of 68030 format A and B frames, MC68030UM p. 8-34. */
struct fault_frame {
    uint16_t sr;
    uint32_t pc;
    uint16_t format, internal, ssw, pipe[2];
    uint32_t address;
} __packed;

static struct fault_frame record;
static vaddr_t frame_sp;
static unsigned status;
static volatile enum { IDLE, LOAD, STORE } expected;

void leo_buserr(void);
uint32_t leo_load(vaddr_t);
uint32_t leo_store(vaddr_t);
void leo_repair(const struct fault_frame *, unsigned);

void
leo_repair(const struct fault_frame *frame, unsigned mmusr)
{
    extern char leo_read_fault[], leo_write_fault[], leo_write_done[];
    const bool store = expected == STORE;
    const bool boundary = frame->format == 0xa008;
    const vaddr_t pc = store ?
        (vaddr_t)(boundary ? leo_write_done : leo_write_fault) :
        (vaddr_t)leo_read_fault;

    if (expected == IDLE || (frame->format != 0xb008 && !(store && boundary)) ||
        frame->pc != pc || frame->address != leo_probe_va + (store ? 8 : 4) ||
        /* Ignore internal restart bits, MC68030UM pp. 8-28 to 8-31. */
        (frame->ssw & 0xf1f7) != (store ? 0x105 : 0x145) ||
        mmusr != (store ? 0x802 : 0x402))
        for (;;) {}
    expected = IDLE;
    record = *frame;
    frame_sp = (vaddr_t)frame;
    status = mmusr;
    if (store)
        unmap_probe();
    map_probe(store, VM_PROT_READ | VM_PROT_WRITE);
}

static void
report_fault(const char *name, uint32_t result)
{
    char line[128];

    if (expected != IDLE)
        for (;;) {}
    snprintf(line, sizeof(line),
        "%s SR=%04x PC=%08x FMT=%04x SSW=%04x VA=%08x SP=%08x MMUSR=%04x result=%08x\r\n",
        name, record.sr, record.pc, record.format, record.ssw, record.address,
        (unsigned)frame_sp, status, result);
    early_puts(line);
    if (result != (status == 0x402 ? 0xabcdef01 : 0x89abcdef))
        for (;;) {}
    unmap_probe();
}

static void
probe_mmu(void)
{
    char line[80];
    uint32_t (*code)(void) = (void *)leo_probe_va;

    for (unsigned i = 0; i < 2; i++) {
        leo_pages[i][0] = i ? 0x702b4e75 : 0x702a4e75; /* moveq #43/42,d0; rts */
        leo_pages[i][1] = i ? 0x87654321 : 0x12345678;
        map_probe(i, VM_PROT_READ | VM_PROT_EXECUTE);
        unsigned value = code();
        uint32_t data = *(volatile uint32_t *)(leo_probe_va + 4);
        unmap_probe();
        snprintf(line, sizeof(line), "VA=%08x PA=%08x code=%u data=%08x\r\n",
            (unsigned)leo_probe_va, (unsigned)leo_pages[i], value, data);
        early_puts(line);
        if (value != 42 + i || data != (i ? 0x87654321 : 0x12345678))
            for (;;) {}
    }

    void *saved = vec_get_entry(VECI_BUSERR);
    vec_set_entry(VECI_BUSERR, leo_buserr);
    leo_pages[0][1] = 0xabcdef01;
    expected = LOAD;
    report_fault("read", leo_load(leo_probe_va + 4));
    map_probe(1, VM_PROT_READ);
    expected = STORE;
    report_fault("write", leo_store(leo_probe_va + 8));
    vec_set_entry(VECI_BUSERR, saved);
}

#endif

void
leo_mapped(void)
{
    leo_io = (volatile uint8_t *)leo_iova;
    phys_seg_list[0] = (phys_seg_list_t) {
        .ps_start = 0, .ps_end = leo_ram,
        .ps_avail_start = leo_nextpa,
        .ps_avail_end = leo_ram - MONITOR_RESERVE
    };
    machine_init_common(leo_nextpa);
    uvm_physseg_t seg = uvm_physseg_get_first();
    if (!uvm_physseg_valid_p(seg) || seg != uvm_physseg_get_last())
        for (;;) {}
    leo_free_start = ptoa(uvm_physseg_get_avail_start(seg));
    leo_free_end = ptoa(uvm_physseg_get_avail_end(seg));
    if (leo_free_start != leo_nextpa ||
        leo_free_end != leo_ram - MONITOR_RESERVE - round_page(MSGBUFSIZE))
        for (;;) {}
    early_puts("NetBSD/" MACHINE " 68030 post-MMU\r\n");
#ifdef LEOSYSTEM
    boothowto = RB_SINGLE;
    dumpspec = "none";
#else
    probe_mmu();
#endif
}

#ifdef LEOSYSTEM
void leo_bridge_attach(void);
#endif

static int
mainbus_match(device_t parent, cfdata_t cf, void *aux)
{
    return 1;
}

static void
mainbus_attach(device_t parent, device_t self, void *aux)
{
    aprint_normal("\n");
#ifdef LEOSYSTEM
    leo_bridge_attach();
#if NLEOSD > 0
    booted_device = config_found(self, NULL, NULL, CFARGS_NONE);
    if (!booted_device)
        panic("missing SD root");
#endif
#endif
}

CFATTACH_DECL_NEW(mainbus, 0, mainbus_match, mainbus_attach, NULL, NULL);

void
cpu_configure(void)
{
    m68k_intr_init(NULL);
    if (config_rootfound("mainbus", NULL) == NULL)
        panic("no mainbus");
    spl0();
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

#ifndef LEOSYSTEM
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

#endif

void
setstatclockrate(int rate)
{
    /* No separate statistical clock. */
}
