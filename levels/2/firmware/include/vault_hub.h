/* Registers of the vault hub: keypad, bolt and the non-volatile store. Do not change this file;
 * the grader builds your firmware with its own copy. */
#ifndef VAULT_HUB_H
#define VAULT_HUB_H

#include <stdint.h>

#define HUB_BASE 0x50030000u
#define HUB_IRQ 45

#define HUB_ID 0x00u                       /* R  0x50564C54                                       */
#define HUB_EVENT 0x04u                    /* R  bits below; reading takes the interrupt back     */
#define HUB_SLOT 0x08u                     /* R  slot number of the entry, 0..15                  */
#define HUB_OP 0x0Cu                       /* R  what the entry asks for: HUB_OP_OPEN, HUB_OP_CHANGE */
#define HUB_DIGIT(i) (0x10u + 4u * (i))    /* R  digit i of the entry, i = 0..5, each 0..9        */
#define HUB_NEW(i) (0x28u + 4u * (i))      /* R  digit i of the new PIN, when the entry is a change */
#define HUB_RESULT 0x40u                   /* W  the answer: the nurse's display shows it at once */
#define HUB_BOLT 0x44u                     /* W  1 drives the bolt open, 0 lets it close          */
#define HUB_LID 0x48u                      /* R  1 while the lid of the lock's case is open       */
#define HUB_NV_ADDR 0x50u                  /* W  word index in the store, 0..255: two pages of 128 */
#define HUB_NV_PROG 0x54u                  /* W  program that word; bits can only be cleared      */
#define HUB_NV_ERASE 0x58u                 /* W  erase page 0 or 1: every word becomes 0xFFFFFFFF */
#define HUB_NV_DATA 0x5Cu                  /* R  the word at HUB_NV_ADDR                          */
#define HUB_PIN(slot) (0x80u + 4u * (slot)) /* R  PIN a slot left the factory with, one digit per nibble, digit 0 in
                                             *    bits 23..20; HUB_PIN_EMPTY: nobody has the slot */

#define HUB_EVENT_ENTRY 1u /* an entry waits             */
#define HUB_EVENT_LID 2u   /* the lid opened or closed   */
#define HUB_OP_OPEN 0u     /* open the cabinet           */
#define HUB_OP_CHANGE 1u   /* take HUB_NEW as the PIN    */

#define HUB_SLOTS 16u
#define HUB_MANAGER 15u /* the manager's slot */

#define HUB_NV_PAGES 2u
#define HUB_NV_PAGE_WORDS 128u

#define HUB_PIN_EMPTY 0xFFFFFFFFu

enum hub_result {
	HUB_OPEN = 1,
	HUB_WRONG = 2,
	HUB_LOCKED = 3,
	HUB_CHANGED = 4,
};

/* Given (src/hub.c). Use these two for every access, not a pointer of your own: the tests on the host
 * replace them. */
uint32_t hub_read(uint32_t reg);
void hub_write(uint32_t reg, uint32_t value);

#endif
