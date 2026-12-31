#!/bin/sh
# Compile the payload and print its bytes. Needs arm-none-eabi-gcc (MSYS2 UCRT64 on Windows).
# Usage: sh tools/firmware-patch/build.sh OUTPUT_DIR
set -e
here=$(cd "$(dirname "$0")" && pwd)
out=${1:?output directory}
arm-none-eabi-gcc -mcpu=cortex-m3 -mthumb -Os -ffreestanding -fno-unwind-tables -Wall -Wextra -Werror \
  -nostdlib -Wl,-Ttext=0x08035f94,-e,ov_select,--build-id=none \
  -Wl,--defsym=stock_select=0x080260ff,--defsym=stock_back=0x08026327 \
  -Wl,--defsym=stock_previous=0x08025c19,--defsym=stock_next=0x08025e67 \
  "$here/select_latch.c" -o "$out/select_latch.elf"
arm-none-eabi-objcopy -O binary -j .text "$out/select_latch.elf" "$out/select_latch.payload"
arm-none-eabi-objdump -d "$out/select_latch.elf"
od -An -v -tx1 "$out/select_latch.payload" | tr -d ' \n'; echo
