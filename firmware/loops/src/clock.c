/* 170 MHz core clock, from the crystal when it starts, and delays counted
 * in ticks of that clock. */

#include "board.h"

#define CRYSTAL_HZ 24000000u /* fitted on the Nucleo-G431RB and G474RE */
#define INTERNAL_HZ 16000000u
#define PLL_INPUT_HZ 4000000u
#define PLL_MULTIPLIER (2u * SYSCLK_HZ / PLL_INPUT_HZ) /* its output is halved */
#define CRYSTAL_TIMEOUT_TICKS (INTERNAL_HZ / 10u)      /* 100 ms */

_Static_assert(PLL_MULTIPLIER * PLL_INPUT_HZ == 2u * SYSCLK_HZ, "no PLL setting for SYSCLK_HZ");

static bool start_crystal(void) {
    const uint32_t start = DWT->CYCCNT;
    RCC->CR |= RCC_CR_HSEON;
    while (!(RCC->CR & RCC_CR_HSERDY)) {
        if (DWT->CYCCNT - start > CRYSTAL_TIMEOUT_TICKS) {
            return false;
        }
    }
    return true;
}

static void start_pll(bool crystal) {
    const uint32_t divider = (crystal ? CRYSTAL_HZ : INTERNAL_HZ) / PLL_INPUT_HZ;
    RCC->PLLCFGR = (crystal ? RCC_PLLCFGR_PLLSRC_HSE : RCC_PLLCFGR_PLLSRC_HSI) |
                   ((divider - 1u) << RCC_PLLCFGR_PLLM_Pos) |
                   (PLL_MULTIPLIER << RCC_PLLCFGR_PLLN_Pos) | RCC_PLLCFGR_PLLREN;
    RCC->CR |= RCC_CR_PLLON;
    while (!(RCC->CR & RCC_CR_PLLRDY)) {
    }
}

/* Above 150 MHz, RM0440 6.1.5 asks for the boost range, and for a halved
 * bus until 1 us after the switch. */
bool clock_init(void) {
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0u;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
    const bool crystal = start_crystal();

    RCC->APB1ENR1 |= RCC_APB1ENR1_PWREN;
    (void)RCC->APB1ENR1; /* lets the clock reach the peripheral */
    RCC->CFGR |= RCC_CFGR_HPRE_DIV2;
    PWR->CR5 &= ~PWR_CR5_R1MODE;
    FLASH->ACR = (FLASH->ACR & ~FLASH_ACR_LATENCY) | FLASH_ACR_LATENCY_4WS | FLASH_ACR_PRFTEN;
    while ((FLASH->ACR & FLASH_ACR_LATENCY) != FLASH_ACR_LATENCY_4WS) {
    }
    start_pll(crystal);
    RCC->CFGR = (RCC->CFGR & ~RCC_CFGR_SW) | RCC_CFGR_SW_PLL;
    while ((RCC->CFGR & RCC_CFGR_SWS) != RCC_CFGR_SWS_PLL) {
    }
    delay_us(1u);
    RCC->CFGR &= ~RCC_CFGR_HPRE;
    return crystal;
}

void delay_us(uint32_t us) {
    const uint32_t start = DWT->CYCCNT;
    while (DWT->CYCCNT - start < us * TICKS_PER_US) {
    }
}
