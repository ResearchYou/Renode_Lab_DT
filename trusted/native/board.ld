/* board.c and rpc_server.c in the memory board.py adds at 0x90000000; flash and SRAM belong to
 * the channel ELF. */
ENTRY(pg_board_start)
SECTIONS
{
    . = 0x90000000;
    .text : { KEEP(*(.vectors)) *(.text*) *(.rodata*) }
    .ARM.exidx : { *(.ARM.exidx*) }
    .data : { *(.data*) }
    .bss : { *(.bss*) *(COMMON) }
    pg_stack_top = 0x90100000;
    ASSERT(. < 0x900F0000, "too large")
}
