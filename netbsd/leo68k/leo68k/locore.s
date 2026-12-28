#include "opt_m68k_arch.h"
#include "opt_md.h"
#include "assym.h"
#include <machine/asm.h>
#include <m68k/m68k/locore_data.s>

        .text
GLOBAL(kernel_text)
ASENTRY_NOPROFILE(start)
        movl    %d0,_C_LABEL(leo_ram)
        movl    %a1,_C_LABEL(leo_io)
        movw    #PSL_HIGHIPL,%sr
        lea     _ASM_LABEL(tmpstk),%a0
        INIT_KSP(%a0)
        jbsr    _C_LABEL(leo_boot)
ASGLOBAL(leo_handoff)
/* The kernel is linked at its physical address. Keep caches disabled
 * for the diagnostic, including code executed through temporary aliases. */
#define RELOC(var, reg) lea _C_LABEL(var),reg
#include <m68k/m68k/mmu_enable.s>
Lmmuenabled:
        lea     _ASM_LABEL(tmpstk),%a0
        INIT_KSP(%a0)
        jbsr    _C_LABEL(vec_init)
        jbsr    _C_LABEL(pmap_bootstrap2)
        INIT_KSP(%a0)
        jbsr    _C_LABEL(leo_mapped)
#ifdef MEMORY_DISK_IS_ROOT
        jra     _C_LABEL(main)
#else
ASGLOBAL(leo_wait)
        bra.s   .

/* Aligned, single-transfer faults. Keep the two instructions and
 * boundary PC visible in the linked image for independent checks. */
ENTRY_NOPROFILE(leo_load)
        movl    %sp@(4),%a0
        movw    #0x2711,%sr
GLOBAL(leo_read_fault)
        movl    %a0@,%d0
        rts

ENTRY_NOPROFILE(leo_store)
        movl    %sp@(4),%a0
        movl    #0x89abcdef,%d0
        movw    #0x2710,%sr
GLOBAL(leo_write_fault)
        movl    %d0,%a0@
GLOBAL(leo_write_done)
        movl    %a0@,%d0
        rts

/* MC68030UM Table 8-6. Preserve all interrupted state, including
 * the pipeline words and data buffer used by RTE. */
ENTRY_NOPROFILE(leo_buserr)
        moveml  %d0-%d1/%a0-%a1,%sp@-
        lea     %sp@(16),%a1
        movl    %a1@(16),%a0
        btst    #6,%a1@(11)
        beq.s   1f
        ptestr  #5,%a0@,#7
        bra.s   2f
1:      ptestw  #5,%a0@,#7
2:      subql   #2,%sp
        pmove   %psr,%sp@
        clrw    %sp@-
        movl    %a1,%sp@-
        jbsr    _C_LABEL(leo_repair)
        addql   #8,%sp
        moveml  %sp@+,%d0-%d1/%a0-%a1
        rte

#endif
        .data
GLOBAL(cputype)
        .long   CPU_68030
GLOBAL(mmutype)
        .long   MMU_68030
BSS(esym,4)
