/* The few STM32F103 registers this firmware uses, from the public reference manual (RM0008). */
#ifndef OV_STM32F1_H
#define OV_STM32F1_H

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed char s8;
typedef short s16;
typedef int s32;

#define REG32(a) (*(volatile u32 *)(a))

#define RCC_CR REG32(0x40021000u)
#define RCC_CFGR REG32(0x40021004u)
#define RCC_CIR REG32(0x40021008u)
#define RCC_APB2RSTR REG32(0x4002100Cu)
#define RCC_APB1RSTR REG32(0x40021010u)
#define RCC_AHBENR REG32(0x40021014u)
#define RCC_APB2ENR REG32(0x40021018u)
#define RCC_APB1ENR REG32(0x4002101Cu)
#define FLASH_ACR REG32(0x40022000u)

#define AFIO_MAPR REG32(0x40010004u)
#define GPIOA 0x40010800u
#define GPIOB 0x40010C00u
#define GPIO_CRL(p) REG32((p) + 0x00u)
#define GPIO_CRH(p) REG32((p) + 0x04u)
#define GPIO_IDR(p) REG32((p) + 0x08u)
#define GPIO_ODR(p) REG32((p) + 0x0Cu)

#define TIM1 0x40012C00u
#define TIM2 0x40000000u
#define TIM3 0x40000400u
#define TIM_CR1(t) REG32((t) + 0x00u)
#define TIM_SMCR(t) REG32((t) + 0x08u)
#define TIM_DIER(t) REG32((t) + 0x0Cu)
#define TIM_EGR(t) REG32((t) + 0x14u)
#define TIM_CCMR1(t) REG32((t) + 0x18u)
#define TIM_CCMR2(t) REG32((t) + 0x1Cu)
#define TIM_CCER(t) REG32((t) + 0x20u)
#define TIM_CNT(t) REG32((t) + 0x24u)
#define TIM_PSC(t) REG32((t) + 0x28u)
#define TIM_ARR(t) REG32((t) + 0x2Cu)
#define TIM_CCR4(t) REG32((t) + 0x40u)

#define USART2_DR 0x40004404u
#define USART2_BRR REG32(0x40004408u)
#define USART2_CR1 REG32(0x4000440Cu)
#define USART2_CR3 REG32(0x40004414u)

#define DMA_CCR(n) REG32(0x40020008u + 20u * ((n) - 1u))
#define DMA_CNDTR(n) REG32(0x4002000Cu + 20u * ((n) - 1u))
#define DMA_CPAR(n) REG32(0x40020010u + 20u * ((n) - 1u))
#define DMA_CMAR(n) REG32(0x40020014u + 20u * ((n) - 1u))

#define IWDG_KR REG32(0x40003000u)
#define IWDG_PR REG32(0x40003004u)
#define IWDG_RLR REG32(0x40003008u)

#define SYST_CSR REG32(0xE000E010u)
#define SYST_RVR REG32(0xE000E014u)
#define SYST_CVR REG32(0xE000E018u)
#define NVIC_ICER(n) REG32(0xE000E180u + 4u * (n))
#define NVIC_ICPR(n) REG32(0xE000E280u + 4u * (n))
#define SCB_VTOR REG32(0xE000ED08u)
#define SCB_AIRCR REG32(0xE000ED0Cu)

/* Converter 1, pedals */
#define ADC1_CR1 REG32(0x40012404u)
#define ADC1_SQR1 REG32(0x4001242Cu)

/* Main chip only */
#define RCC_CSR REG32(0x40021024u)
#define FLASH_KEYR REG32(0x40022004u)
#define FLASH_SR REG32(0x4002200Cu)
#define FLASH_CR REG32(0x40022010u)
#define FLASH_AR REG32(0x40022014u)
#define GPIOC 0x40011000u
#define GPIO_BSRR(p) REG32((p) + 0x10u)
#define GPIO_BRR(p) REG32((p) + 0x14u)
#define USART1 0x40013800u
#define USART2 0x40004400u
#define USART3 0x40004800u
#define USART_SR(u) REG32((u) + 0x00u)
#define USART_DR(u) REG32((u) + 0x04u)
#define USART_BRR(u) REG32((u) + 0x08u)
#define USART_CR1(u) REG32((u) + 0x0Cu)
#define USART_CR3(u) REG32((u) + 0x14u)
#define ADC1_CR2 REG32(0x40012408u)
#define ADC1_SMPR2 REG32(0x40012410u)
#define ADC1_SQR3 REG32(0x40012434u)
#define ADC1_DR REG32(0x4001244Cu)
#define ADC1_SR REG32(0x40012400u)
#define PWR_CR REG32(0x40007000u)
#define BKP_DR1 REG32(0x40006C04u)
#define USB_EP(n) REG32(0x40005C00u + 4u * (n))
#define USB_CNTR REG32(0x40005C40u)
#define USB_ISTR REG32(0x40005C44u)
#define USB_DADDR REG32(0x40005C4Cu)
#define USB_BTABLE REG32(0x40005C50u)
/* Not in an STM32F103. On the wheel's chip, 1 switches on the resistor that tells a computer we are there. */
#define USB_PULL_UP REG32(0x40005C54u)
/* USB packet memory: 16-bit cells, one every four bytes */
#define USB_PMA(offset) REG32(0x40006000u + 2u * (offset))

#endif
