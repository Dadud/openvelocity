/* The loader owns flash below 0x08010000. Our program gets the panel's 36 KB slot. */
MEMORY
{
  FLASH (rx) : ORIGIN = 0x08010000, LENGTH = 0x9000
  RAM (rw) : ORIGIN = 0x20000000, LENGTH = 16K
}
_stack_top = ORIGIN(RAM) + LENGTH(RAM);
ENTRY(reset_handler)
SECTIONS
{
  .text : { KEEP(*(.vectors)) *(.early) *(.text*) *(.rodata*) . = ALIGN(4); } > FLASH
  _data_load = LOADADDR(.data);
  .data : { . = ALIGN(4); _data_start = .; *(.data*) . = ALIGN(4); _data_end = .; } > RAM AT > FLASH
  .bss (NOLOAD) : { . = ALIGN(4); _bss_start = .; *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; } > RAM
  /DISCARD/ : { *(.comment) *(.ARM.*) *(.note*) }
}
