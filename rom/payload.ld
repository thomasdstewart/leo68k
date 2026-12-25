OUTPUT_ARCH(m68k)
ENTRY(start)
PHDRS {
    code PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
}
SECTIONS {
    .text 0x10000 : { *(.text) } :code
    .data 0x12000 : { *(.data) } :data
    .bss (NOLOAD) : { *(.bss) } :data
}
