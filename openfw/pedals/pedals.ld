/*
 * The loader owns flash below 0x08008000, our settings are at 0x0800A000 and the mark that asks for the loader at
 * 0x0800D000 (EV-261). The loader erases 0x08010000 to 0x08030000 for a new program, so we stay inside that.
 */
MEMORY
{
  FLASH (rx) : ORIGIN = 0x08010000, LENGTH = 0x20000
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
