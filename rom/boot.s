/* Destructive cold-start diagnostic. No calls, stack, interrupts or peripherals.
   A6 always addresses the local latch. D7 holds the failure pulse count. */
        .include "leo68k_map.inc"
        .global rom_base, rom_last, ram_top, ram_entry, scratch, reset
        .equ    rom_base, LEO_ROM_BASE
        .equ    rom_last, LEO_ROM_END
        .equ    ram_top, LEO_DRAM_END+1
        .equ    bank1, LEO_DRAM_BASE+LEO_DRAM_SIZE/2
        .equ    ram_entry, LEO_DRAM_BASE+0x1000
        .equ    scratch, LEO_DRAM_BASE+0x2000
        .equ    dark, LEO_LATCH_ROM_OFF_MASK
        .equ    lit, dark+LEO_LATCH_LED_MASK
        .equ    ticks, 65536

        .section .vectors,"a"
        .long   ram_top, reset

        .text
reset:
        nop                             /* Match the Step 6 prefetch. */
        nop
        move.l  #0x0808,%d0             /* CD and CI, both enable bits clear. */
        movec   %d0,%cacr
        movea.l #LEO_LOCAL_BASE,%a6
        move.b  #dark,(%a6)             /* Drop overlay before any RAM access. */

        /* Each byte write must change exactly its own lane. Test the
           matching byte read and all neighbours before the next write. */
        .macro  lane offset, value, expected
        move.b  #\value,\offset(%a0)
lane_read_\offset:
        cmpi.b  #\value,\offset(%a0)
        bne.w   fail
        cmpi.l  #\expected,(%a0)
        bne.w   fail
        addq.l  #1,%d7
        .endm
        moveq   #1,%d7
        movea.l #LEO_DRAM_BASE,%a0
        moveq   #0,%d0
lanes:
        move.l  %d0,(%a0)
        lane    0,0x12,0x12000000
        lane    1,0x34,0x12340000
        lane    2,0x56,0x12345600
        lane    3,0x78,0x12345678
        adda.l  #LEO_DRAM_SIZE/2,%a0
        cmpa.l  #ram_top,%a0
        bne.s   lanes

        /* Fill BOTH banks before reading either, so an A24 alias is visible.
           Complementing the mask toggles every data bit at every address. */
        movea.l #ram_top,%a1
        move.l  #0x55aa55aa,%d1
fill:
        movea.l #LEO_DRAM_BASE,%a0
store:
        move.l  %a0,%d0
        eor.l   %d1,%d0
        move.l  %d0,(%a0)+
        cmpa.l  %a1,%a0
        bne.s   store

verify:
        movea.l #LEO_DRAM_BASE,%a0
compare:
        move.l  %a0,%d0
        eor.l   %d1,%d0
        cmp.l   (%a0),%d0
        bne.s   mismatch
        addq.l  #4,%a0
        cmpa.l  %a1,%a0
        bne.s   compare
        cmpi.l  #11,%d7                /* Second pass complete? */
        beq.s   copy
        not.l   %d1
        addq.l  #2,%d7
        bra.s   fill
mismatch:
        cmpa.l  #bank1,%a0
        bcs.s   fail
        addq.l  #1,%d7
        bra.s   fail

copy:
        moveq   #13,%d7
        movea.l #ram_source,%a0
        movea.l #ram_entry,%a1
        movea.l #ram_limit,%a2
copy_word:
        move.l  (%a0)+,(%a1)+
        cmpa.l  %a2,%a0
        bne.s   copy_word
check_copy:
        movea.l #ram_source,%a0
        movea.l #ram_entry,%a1
check_word:
        move.l  (%a0)+,%d0
        cmp.l   (%a1)+,%d0
        bne.s   fail
        cmpa.l  %a2,%a0
        bne.s   check_word
        moveq   #14,%d7
        jmp     ram_entry.l

        /* Repeat D7 flashes, separated by an extra five dark units.
           Keep the first bad address in A0 for a full-array mismatch. */
        .macro  delay units
        move.l  #ticks*\units,%d2
1:      subq.l  #1,%d2
        bne.s   1b
        .endm
fail:
        move.l  %d7,%d3
pulse:
        move.b  #lit,(%a6)
        delay   1
        move.b  #dark,(%a6)
        delay   1
        subq.l  #1,%d3
        bne.s   pulse
        delay   5
repeat:
        bra.s   fail

        .section .ramtest,"ax"
ram_test:
        lea     ram_test(%pc),%a0
        cmpa.l  #ram_entry,%a0
        bne.s   ram_failure
        move.l  #0x68c030a5,scratch.l
scratch_read:
        cmpi.l  #0x68c030a5,scratch.l
        bne.s   ram_failure
        move.b  #lit,(%a6)             /* Only RAM code can signal steady pass. */
passed:
        .ifdef MONITOR
        jmp     monitor_start.l
        .else
        bra.s   passed
        .endif
ram_failure:
        jmp     fail.l

        .ifdef MONITOR
        .text
        .global offline, launch
monitor_start:
        clr.b   scratch.l              /* Diagnostic done. Shadow the dark phase for faults. */
        /* Reset sets VBR=0. Install all handlers before probing I/O. */
        movea.l #0,%a0
        move.l  #ram_top,(%a0)+
        move.l  #reset,(%a0)+
        move.l  #253,%d0
1:      move.l  #offline,(%a0)+
        dbra    %d0,1b
        jsr     monitor.l
offline:
        tst.b   scratch.l
        beq.s   offline_wait
        move.b  #lit,LEO_LOCAL_BASE.l  /* No RP access on the exception path. */
offline_wait:
        bra.s   offline_wait

launch:
        movea.l 4(%sp),%a0             /* Sole argument, validated entry PC. */
        movea.l #LEO_IO_BASE,%a1
        move.l  #LEO_DRAM_SIZE,%d0
        movea.l #ram_top,%sp
        move.w  #0x2700,%sr
        jmp     (%a0)
        .endif
