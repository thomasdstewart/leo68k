#ifndef _LEO68K_PMAP_H_
#define _LEO68K_PMAP_H_
#include <m68k/mmu_30.h>
#include <m68k/mmu_40.h>
#define CPUINFO_VA 0xfe000000
#include <m68k/pmap_68k.h>

/* MC68030UM pp. 9-51, 9-53. SG is reserved on the integrated MMU. */
#undef MMU51_SRP_BITS
#define MMU51_SRP_BITS (DTE51_LOWER | DT51_SHORT)
#define PMAP_MACHINE_CHECK_BOOTSTRAP_ALLOCATIONS
void pmap_machine_check_bootstrap_allocations(paddr_t, paddr_t);
#endif
