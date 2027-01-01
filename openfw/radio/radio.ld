/* The loader owns flash below 0x1000. The stock program's slot is 0x2c000 long. The memory from 0x70000 belongs to the chip's
   saved data, where the paired rim's number is. */
MEMORY
{
  FLASH (rx) : ORIGIN = 0x00001000, LENGTH = 0x2C000
  RAM (rw) : ORIGIN = 0x20000000, LENGTH = 32K
}
_stack_top = ORIGIN(RAM) + LENGTH(RAM);
ENTRY(_start)
SECTIONS
{
  .text : { KEEP(*(.start)) *(.text*) *(.rodata*) *(.srodata*) . = ALIGN(4); } > FLASH
  .data : { *(.data*) *(.sdata*) } > RAM
  ASSERT(SIZEOF(.data) == 0, "start.S copies no variables with a value")
  .bss (NOLOAD) : { . = ALIGN(4); _bss_start = .; *(.bss*) *(.sbss*) *(COMMON) . = ALIGN(4); _bss_end = .; } > RAM
  /DISCARD/ : { *(.comment) *(.riscv.attributes) *(.note*) *(.eh_frame*) }
}
