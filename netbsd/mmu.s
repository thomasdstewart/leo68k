/* Step 15C. Freestanding supervisor program. No host-prepared vectors or tables. */
        .equ vectors, 0x12000
        .equ root,    0x13000
        .equ low,     0x14000
        .equ high,    0x15000
        .equ top,     0x19000
        .equ alias,   0x803000
        .equ missing, 0x804000
        .equ locked,  0x805000
        .equ code,    0x806000
        .global start, passed, failed, handler, read_fault, write_done, translated
        .global tc_out, srp_out, stale, fresh, read_status, write_status
        .global read_result, write_result, restored, read_count, write_count
        .text
start:
        move.w  #0x2700,%sr
        lea     top,%sp
        move.l  #handler,vectors+8
        move.l  #vectors,%d0
        movec   %d0,%vbr
        move.l  #low+2,root
        move.l  #high+2,root+8
        lea     low+16*4,%a0
        move.l  #0x10001,%d0
        moveq   #8,%d1
1:      move.l  %d0,(%a0)+
        addi.l  #4096,%d0
        dbra    %d1,1b
        move.l  #0x20001,high+12
        clr.l   high+16              /* invalid leaf, even with dirty RAM */
        move.l  #0x23005,high+20
        move.l  #0x24001,high+24
        move.l  #0x12345678,0x20034
        move.l  #0x87654321,0x21034
        move.l  #0xabcdef01,0x22004
        move.l  #0x7c2b4e75,0x25000    /* moveq #43,d6 / rts */
        move.l  #0x7c2a4e75,0x24000    /* moveq #42,d6 / rts */
        lea     srp,%a0
        pmove   (%a0),%srp
        pmove   %srp,8(%a0)
        lea     tc,%a0
        pflusha
        pmove   (%a0),%tc
translated:
        pmove   %tc,4(%a0)
        jsr     code
        cmpi.l  #42,%d6
        bne     failed

        move.l  #0x25001,high+24
        lea     alias+0x34,%a1
        move.l  (%a1),%d2
        move.l  #0x21001,high+12
        move.l  (%a1),stale
        cmp.l   stale,%d2
        bne     failed
        pflusha
        jsr     code
        cmpi.l  #43,%d6
        bne     failed
        move.l  (%a1),fresh
        cmpi.l  #0x87654321,fresh
        bne     failed

        lea     missing+4,%a1
        move.w  #0x2711,%sr
read_fault:
        move.l  (%a1),%d5
        move.l  %d5,read_result
        lea     locked+8,%a1
        move.l  (%a1),%d3            /* cache the read-only translation */
        move.l  #0x89abcdef,%d0
        move.w  #0x2710,%sr
        move.l  %d0,(%a1)
write_done:
        move.w  %sr,restored
        move.l  (%a1),write_result
        cmpi.l  #0x89abcdef,write_result
        bne     failed
        cmpi.l  #0xabcdef01,read_result
        bne     failed
        cmpa.l  #top,%sp
        bne     failed
passed:
        bra.s   .
failed:
        illegal

handler:
        movea.l 16(%sp),%a2
        cmpi.w  #0xb008,6(%sp)
        bne.s   store
        addq.l  #1,read_count
        ptestr  #5,(%a2),#7
        lea     read_status,%a3
        pmove   %psr,(%a3)
        move.l  #0x22001,high+16
flush_read:
        pflusha
        rte
store:
        cmpi.w  #0xa008,6(%sp)
        bne     failed
        addq.l  #1,write_count
        ptestw  #5,(%a2),#7
        lea     write_status,%a3
        pmove   %psr,(%a3)
        moveq   #0,%d0                /* retry must use the stacked buffer */
        move.l  #0x23001,high+20
flush_write:
        pflusha
        rte

        .data
srp:    .long   0x80000002,root
srp_out: .space 8
tc:     .long   0x82c0aa00
tc_out: .space  4
stale:  .space  4
fresh:  .space  4
read_result: .space 4
write_result: .space 4
read_count: .space 4
write_count: .space 4
read_status: .space 2
write_status: .space 2
restored: .space 2
