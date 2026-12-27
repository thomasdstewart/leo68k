OUTPUT_ARCH(m68k)
ENTRY(reset)

SECTIONS
{
    .vectors rom_base : { KEEP(*(.vectors)) }
    .text : { *(.text .text.*) *(.rodata .rodata.*) . = ALIGN(4); }

    /* Execute at a DRAM address, store directly after the high ROM code. */
    .ramtest ram_entry : AT(ADDR(.text) + SIZEOF(.text)) {
        *(.ramtest)
        *(.ramtest.flash)
        . = ALIGN(4);
    }
    ram_source = LOADADDR(.ramtest);
    ram_limit = ram_source + SIZEOF(.ramtest);
    .last rom_last : AT(rom_last) { BYTE(0xff) }

    ASSERT(SIZEOF(.vectors) == 8 && reset == rom_base + 8, "Unexpected reset layout")
    ASSERT(ram_limit <= rom_last, "Flash overflow")
    ASSERT(SIZEOF(.ramtest) > 0 && ADDR(.ramtest) + SIZEOF(.ramtest) <= scratch,
           "Invalid DRAM payload")
    ASSERT(scratch + 4 <= ram_top, "Scratch outside RAM")
    ASSERT(SIZEOF(.data) == 0 && SIZEOF(.bss) == 0, "No runtime data allowed")
}
