OUTPUT_ARCH(m68k)
ENTRY(start)
PHDRS {
    text PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
}
SECTIONS {
    . = 0x10000;
    .text : { *(.text .text.*) } :text
    .rodata : { *(.rodata .rodata.*) *(.eh_frame) } :text
    . = ALIGN(4096);
    etext = .;
    .data : { *(.data .data.*) } :data
    edata = .;
    .bss (NOLOAD) : { *(.bss .bss.*) *(COMMON) . = ALIGN(4); } :data
    end = .;
    ASSERT(start == 0x10000, "unexpected entry")
    ASSERT(end <= 0x1ff0000, "kernel overlaps monitor stack")
}
