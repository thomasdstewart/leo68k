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
ASGLOBAL(leo_wait)
        bra.s   _ASM_LABEL(leo_wait)

        .data
GLOBAL(cputype)
        .long   CPU_68030
GLOBAL(mmutype)
        .long   MMU_68030
BSS(esym,4)
