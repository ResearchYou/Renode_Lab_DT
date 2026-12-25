/* board.c and rpc_server.c in the memory board.py adds at 0x90000000; flash and SRAM belong to
 * the graded firmware. */
ENTRY(pg_board_replay)
SECTIONS
{
    . = 0x90000000;
    .text : { *(.text*) *(.rodata*) }
    .ARM.exidx : { *(.ARM.exidx*) }
    .data : { *(.data*) }
    .bss : { *(.bss*) *(COMMON) }
    ASSERT(. < 0x900F0000, "too large")
    pg_stack_top = 0x90100000;
    pg_answers = 0x90100000;
    pg_calls = 0x90200000;
}
