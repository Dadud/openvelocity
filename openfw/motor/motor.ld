/*
 * The loader owns flash below 0x08006000 and programs 0xD000 bytes from there. The program's own saved angles are at
 * 0x0804E000 (center) and 0x0804F000 (start angle), far behind it (docs/firmware/part2-motor.md).
 */
MEMORY
{
  FLASH (rx) : ORIGIN = 0x08006000, LENGTH = 0xD000
  RAM (rw) : ORIGIN = 0x20000000, LENGTH = 16K
}
_stack_top = ORIGIN(RAM) + LENGTH(RAM);
ENTRY(reset_handler)
SECTIONS
{
  .text : { KEEP(*(.vectors)) *(.early) *(.text*) *(.rodata*) . = ALIGN(4); } > FLASH
  .bss (NOLOAD) : { . = ALIGN(4); _bss_start = .; *(.bss.look) *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; } > RAM
  _data_load = LOADADDR(.data);
  .data : { . = ALIGN(4); _data_start = .; *(.data*) . = ALIGN(4); _data_end = .; } > RAM AT > FLASH
  /DISCARD/ : { *(.comment) *(.ARM.*) *(.note*) }
}
