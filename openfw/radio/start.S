/* Start-up of our radio program. The loader jumps to the first byte, which is also entry 0 of the interrupt table. */
    .section .start, "ax"
    .option norvc
    .globl _start
_start:
    j reset
    .rept 15
    .word fault
    .endr
    .word timer_interrupt   /* 16 */
    .rept 4
    .word fault
    .endr
    .word link_interrupt    /* 21 */
    .rept 4
    .word fault
    .endr
    .word port0_interrupt   /* 26 */
    .word port1_interrupt
    .rept 5
    .word fault
    .endr
    .word port2_interrupt   /* 33 */
    .word port3_interrupt
    .option rvc

    .text
reset:
    csrci mstatus, 8
    la sp, _stack_top
    la a0, _bss_start
    la a1, _bss_end
1:  bgeu a0, a1, 2f
    sw zero, 0(a0)
    addi a0, a0, 4
    j 1b
2:  /* nothing the loader left running may reach us */
    li a0, 0xE000E180
    li a1, -1
    sw a1, 0(a0)
    sw a1, 4(a0)
    csrw 0x804, zero        /* the chip's own saving of registers: off, the compiler does it */
    la a0, _start
    ori a0, a0, 3           /* a table of addresses */
    csrw mtvec, a0
    call main

/* Anything unexpected restarts the chip. */
fault:
    li a0, 0x40001000
    li a1, 0x57
    li a2, 0xA8
    sb a1, 0x40(a0)
    sb a2, 0x40(a0)
    nop
    nop
    lbu a1, 0x46(a0)
    ori a1, a1, 1
    sb a1, 0x46(a0)
3:  j 3b
