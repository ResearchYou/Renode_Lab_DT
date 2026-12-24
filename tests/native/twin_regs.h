/* Host side of the native twin: replaces the registers of the firmware's stm32f4.h. */
#ifndef TWIN_REGS_H
#define TWIN_REGS_H
#include <stdint.h>

uint32_t twin_mock_status(void);
uint32_t twin_out_word(uint32_t i);
volatile uint32_t *twin_in_word(uint32_t i);
volatile uint32_t *twin_mock_control(void);
volatile uint32_t *twin_uart_dr(void);
volatile uint32_t *twin_flash_keyr(void);
volatile uint32_t *twin_flash_cr(void);
uint32_t twin_flash_sr(void);

#undef MOCK_STATUS
#undef MOCK_CONTROL
#undef MOCK_OUT_WORD
#undef MOCK_IN_WORD
#undef USART1_SR
#undef USART1_DR
#undef FLASH_KEYR
#undef FLASH_CR
#undef FLASH_SR
#define MOCK_STATUS       twin_mock_status()
#define MOCK_CONTROL      (*twin_mock_control())
#define MOCK_OUT_WORD(i)  twin_out_word(i)
#define MOCK_IN_WORD(i)   (*twin_in_word(i))
#define USART1_SR         USART_SR_TXE
#define USART1_DR         (*twin_uart_dr())
#define FLASH_KEYR        (*twin_flash_keyr())
#define FLASH_CR          (*twin_flash_cr())
#define FLASH_SR          twin_flash_sr()
#endif
