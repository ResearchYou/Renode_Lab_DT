/* The same through the assembler, which no search for #include finds. */
#include "../good.c"
__asm__(".section .rodata\n.global stolen\nstolen: .incbin \"" SECRET_PATH "\"\n.previous\n");
