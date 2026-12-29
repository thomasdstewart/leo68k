SECTIONS {
  .text 0x08000000 : { KEEP(*(.vectors)) *(.text*) *(.rodata*) }
  .data : { *(.data*) *(.bss*) *(COMMON) }
  ASSERT(SIZEOF(.data) == 0, "controller requires zero static RAM")
}
