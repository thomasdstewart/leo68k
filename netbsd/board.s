/* Step 15D. Boot via the monitor, map the byte port at a different VA,
   handle a timer interrupt, then deliberately issue an illegal word read. */
        .include "leo68k_map.inc"
        .global start, armed, resume, handler, bad_width, faulted, results
        .global saved_sr, returned_sr, active
        .equ vectors, 0x12000
        .equ root,    0x13000
        .equ pages,   0x14000
        .equ port,    0x81000
        .text
start:
        lea     0x18000,%sp
        move.l  #handler,vectors+4*(24+LEO_SB_IRQ_LEVEL)
        move.l  #faulted,vectors+8
        move.l  #vectors,%d0
        movec   %d0,%vbr
        move.l  #pages+2,root
        move.l  #0x10001,pages+16*4
        move.l  #0x12001,pages+18*4
        move.l  #0x17001,pages+23*4
        move.l  #LEO_IO_BASE+0x41,pages+(port>>12)*4  /* CI, resident */
        lea     srp,%a0
        pmove   (%a0),%srp
        lea     tc,%a0
        pmove   (%a0),%tc
        lea     port,%a1
        lea     results,%a2
        .macro  record reg
        move.b  LEO_SB_\reg(%a1),%d1
        move.b  %d1,(%a2)+
        .endm
        record  ID
        move.b  #0x5a,LEO_SB_SCRATCH(%a1)
        record  SCRATCH
        record  NETWORK_STATUS
        record  NETWORK_DATA
        move.b  %d1,LEO_SB_NETWORK_DATA(%a1)
        record  NETWORK_DATA             /* Empty FIFO sets a diagnostic. */
        record  DIAG_FLAGS
        move.b  #1,LEO_SB_DIAG_FLAGS(%a1)
        record  DIAG_FLAGS
        move.b  #0xa5,LEO_SB_DIAG_SCRATCH(%a1)
        record  DIAG_SCRATCH
        move.b  #1,LEO_SB_RTC_COMMAND(%a1)
        record  RTC_STATUS
        record  RTC_STATUS
        record  RTC_TIME_3
        record  RTC_TIME_2
        record  RTC_TIME_1
        record  RTC_TIME_0
        move.b  #2,LEO_SB_RTC_STATUS(%a1)
        move.b  #0xff,LEO_SB_PANEL_OUT(%a1)
        record  PANEL_OUT
        clr.b   LEO_SB_TIMER_DIV_HI(%a1)
        move.b  #8,LEO_SB_TIMER_DIV_LO(%a1)
        move.b  #1,LEO_SB_TIMER_CONTROL(%a1)
        move.b  #LEO_SB_IRQ_TIMER,LEO_SB_IRQ_MASK(%a1)
armed:                                  /* Harness supplies eight 1 ms samples. */
1:      move.b  LEO_SB_TIMER_STATUS(%a1),%d1
        btst    #0,%d1
        beq.s   1b
        record  PANEL_IN
        record  PANEL_CHANGE
        record  IRQ_ACTIVE              /* Still masked at the CPU. */
        move.w  #0x2015,%sr
resume:
        move.w  %sr,returned_sr
        record  IRQ_ACTIVE
        record  TIMER_STATUS
        lea     LEO_SB_NETWORK_DATA(%a1),%a0
bad_width:
        move.w  (%a0),%d0
        illegal
handler:
        move.w  %sr,saved_sr
        move.b  LEO_SB_IRQ_ACTIVE(%a1),%d0
        move.b  %d0,active
        move.b  #1,LEO_SB_TIMER_STATUS(%a1)
        rte
faulted:
        bra.s   .

        .data
        .space  1024                    /* Vector table at VBR. */
srp:    .long   0x80000002,root
tc:     .long   0x82c0aa00
saved_sr: .word 0
returned_sr: .word 0
active: .byte   0
results: .space 20
        .bss
        .space  0x3000                  /* Zero the two tables at load. */
