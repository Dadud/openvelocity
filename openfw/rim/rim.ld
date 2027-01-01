/* The loader owns flash below 0x8000. The page at 0x1F800 holds the mark that asks for it (EV-251), and the one before it our own note. */
MEMORY
{
  FLASH (rx) : ORIGIN = 0x00008000, LENGTH = 0x17700
  RAM (rw) : ORIGIN = 0x20000000, LENGTH = 64K
}
_stack_top = ORIGIN(RAM) + LENGTH(RAM);
ENTRY(_start)
SECTIONS
{
  .text : { KEEP(*(.start)) *(.text*) *(.rodata*) *(.srodata*) . = ALIGN(4); } > FLASH
  .data : { *(.data*) *(.sdata*) } > RAM
  _image_end = ADDR(.text) + SIZEOF(.text);
  ASSERT(SIZEOF(.data) == 0, "start.S copies no variables with a value")
  .bss (NOLOAD) : { . = ALIGN(4); _bss_start = .; *(.bss*) *(.sbss*) *(COMMON) . = ALIGN(4); _bss_end = .; } > RAM
  /DISCARD/ : { *(.comment) *(.riscv.attributes) *(.note*) *(.eh_frame*) }
}
