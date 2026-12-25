        .include "leo68k_map.inc"
        .global start, finished, bad, zero_area
        .text
start:
        move.w  %sr,%d1
        cmpi.w  #0x2700,%d1
        bne.s   .Lbad
        cmpi.l  #LEO_DRAM_SIZE,%d0
        bne.s   .Lbad
        cmpa.l  #LEO_DRAM_END+1,%sp
        bne.s   .Lbad
        cmpa.l  #start,%a0
        bne.s   .Lbad
        cmpa.l  #LEO_IO_BASE,%a1
        bne.s   .Lbad
        cmpi.l  #0x68c03014,marker
        bne.s   .Lbad
        lea     zero_area,%a2
        move.w  #255,%d2
1:      tst.l   (%a2)+
        bne.s   .Lbad
        dbra    %d2,1b
        lea     message(%pc),%a2
2:      move.b  (%a2)+,%d2
        beq.s   .Lfinished
3:      move.b  LEO_SB_CONSOLE_STATUS(%a1),%d3
        btst    #1,%d3
        beq.s   3b
        move.b  %d2,LEO_SB_CONSOLE_DATA(%a1)
        bra.s   2b
finished:
.Lfinished:
        bra.s   .Lfinished
bad:
.Lbad:
        bra.s   .Lbad
message:
        .asciz  "payload OK\r\n"
        .data
        .fill   128,4,0x12345678
marker: .long   0x68c03014
        .bss
zero_area:
        .space  1024
