# UndaVerde in Renode

Four STM32F4 Discovery boards, one per intersection, run the same firmware. Each drives one
signal head on PB0..PB7, reads its pedestrian button on PC8 and its node number on PC2 and PC3.
USART2 is your console; USART3 is the corridor bus, which is silent at level 1. The signal-head
model and the run scripts belong to the grader. Nothing in this directory changes the grade.
