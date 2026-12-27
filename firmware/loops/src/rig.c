/* One burst on a row loop, then one record of a column loop.
 *
 * Timer 1 makes the burst on its own: in one-pulse mode it stops after as
 * many periods as the repetition counter holds. PWM mode 2 keeps its
 * output low for the first half of each period, hence low as well once
 * the timer has stopped at zero: a driver left high would send 135 mA
 * through its loop. Idle rows are held low, never left floating.
 *
 * The converter then free-runs into memory. Its clock is the core clock
 * divided, so the record starts within 3 ticks (18 ns) of the same
 * instant after every burst. */

#include "board.h"

#define TIMER1_FUNCTION 6u
#define MODE_HELD_LOW 4u
#define MODE_PWM2 7u

#define DMAMUX_ADC1 5u
#define DMAMUX_ADC2 36u
#define REGULATOR_START_US 20u
#define RECORD_TIMEOUT_US 1000u
#define TICKS_PER_SAMPLE (ADC_CLOCK_DIV * ADC_CYCLES_PER_SAMPLE)

/* Errata ES0431: the first conversion after a stop may read input 0
 * (2.5.10), and one done over 1 ms after the last may be wrong (2.5.9). */
#define DROPPED_SAMPLES 2u

/* The command bits of ADC_CR ignore zeros; its regulator bit does not. */
#define ADC_COMMAND(bit) (ADC_CR_ADVREGEN | (bit))

typedef struct {
    uint32_t channel; /* of timer 1 */
    GPIO_TypeDef *port;
    uint32_t pin;
} row_t;

typedef struct {
    GPIO_TypeDef *port;
    uint32_t pin;
    ADC_TypeDef *adc;
    uint32_t input;
    OPAMP_TypeDef *amp; /* reached by the same pin */
    uint32_t amp_select;
    ADC_TypeDef *amp_adc; /* hears the op-amp inside the chip */
    uint32_t amp_input;
} column_t;

static const row_t rows[RIG_SQUARES] = ROW_TABLE;
static const column_t columns[RIG_SQUARES] = COLUMN_TABLE;
static uint16_t record[DROPPED_SAMPLES + LISTEN_SAMPLES];

/* ---- burst ---- */

static void select_row(uint32_t channel) {
    const uint32_t first = channel == 1u ? MODE_PWM2 : MODE_HELD_LOW;
    const uint32_t second = channel == 2u ? MODE_PWM2 : MODE_HELD_LOW;
    const uint32_t third = channel == 3u ? MODE_PWM2 : MODE_HELD_LOW;
    TIM1->CCMR1 = (first << TIM_CCMR1_OC1M_Pos) | (second << TIM_CCMR1_OC2M_Pos);
    TIM1->CCMR2 = third << TIM_CCMR2_OC3M_Pos;
}

static void burst_init(void) {
    RCC->APB2ENR |= RCC_APB2ENR_TIM1EN;
    (void)RCC->APB2ENR;
    select_row(0u);
    TIM1->CR1 = TIM_CR1_OPM;
    TIM1->RCR = BURST_CYCLES - 1u;
    TIM1->CCER = TIM_CCER_CC1E | TIM_CCER_CC2E | TIM_CCER_CC3E;
    TIM1->BDTR = TIM_BDTR_MOE;
    for (uint32_t i = 0; i < RIG_SQUARES; i++) {
        gpio_alternate(rows[i].port, rows[i].pin, TIMER1_FUNCTION);
    }
}

static uint32_t low_ticks(uint32_t period_ticks) {
    return period_ticks - period_ticks / 2u;
}

static void prepare_burst(const row_t *row, uint32_t period_ticks) {
    TIM1->ARR = period_ticks - 1u;
    TIM1->CCR1 = low_ticks(period_ticks);
    TIM1->CCR2 = low_ticks(period_ticks);
    TIM1->CCR3 = low_ticks(period_ticks);
    TIM1->EGR = TIM_EGR_UG; /* loads the repetition counter */
    select_row(row->channel);
}

/* ---- record ---- */

static void converter_init(ADC_TypeDef *adc) {
    adc->CR = 0u; /* leaves deep power-down */
    adc->CR = ADC_CR_ADVREGEN;
    delay_us(REGULATOR_START_US);
    adc->CR = ADC_COMMAND(ADC_CR_ADCAL);
    while (adc->CR & ADC_CR_ADCAL) {
    }
    delay_us(1u); /* four converter cycles at least */
    adc->ISR = ADC_ISR_ADRDY;
    adc->CR = ADC_COMMAND(ADC_CR_ADEN);
    while (!(adc->ISR & ADC_ISR_ADRDY)) {
    }
    adc->SMPR1 = ADC_SAMPLING * 01111111111u; /* inputs 0 to 9, three bits each */
    adc->SMPR2 = ADC_SAMPLING * 0111111111u;  /* inputs 10 to 18 */
    adc->CFGR = ADC_CFGR_CONT | ADC_CFGR_DMAEN | ADC_CFGR_OVRMOD;
}

static void listen_init(void) {
    RCC->AHB1ENR |= RCC_AHB1ENR_DMA1EN | RCC_AHB1ENR_DMAMUX1EN;
    RCC->AHB2ENR |= RCC_AHB2ENR_ADC12EN;
    RCC->APB2ENR |= RCC_APB2ENR_SYSCFGEN; /* clock of the op-amps */
    (void)RCC->APB2ENR;
    for (uint32_t i = 0; i < RIG_SQUARES; i++) {
        gpio_analog(columns[i].port, columns[i].pin);
    }
    ADC12_COMMON->CCR = ADC_CKMODE << ADC_CCR_CKMODE_Pos;
    converter_init(ADC1);
    converter_init(ADC2);
}

/* Gains 2, 4 and 8 are codes 0, 1 and 2. The datasheet asks for 200 ns of
 * sampling behind an op-amp and gets 153 ns: a small constant loss, which
 * the calibration disc removes like any other gain. */
static void amplify(const column_t *column, uint32_t gain) {
    OPAMP1->CSR = 0u;
    OPAMP2->CSR = 0u;
    if (gain == 1u) {
        return;
    }
    const uint32_t setup = (column->amp_select << OPAMP_CSR_VPSEL_Pos) | OPAMP_CSR_VMSEL_1 |
                           ((gain / 4u) << OPAMP_CSR_PGGAIN_Pos) | OPAMP_CSR_HIGHSPEEDEN |
                           OPAMP_CSR_OPAMPINTEN;
    column->amp->CSR = setup;
    column->amp->CSR = setup | OPAMP_CSR_OPAMPxEN;
}

static void prepare_record(ADC_TypeDef *adc, uint32_t input) {
    DMA1_Channel1->CCR = 0u;
    DMA1->IFCR = DMA_IFCR_CTCIF1 | DMA_IFCR_CHTIF1 | DMA_IFCR_CTEIF1;
    DMAMUX1_Channel0->CCR = adc == ADC1 ? DMAMUX_ADC1 : DMAMUX_ADC2;
    DMA1_Channel1->CPAR = (uint32_t)&adc->DR;
    DMA1_Channel1->CMAR = (uint32_t)record;
    DMA1_Channel1->CNDTR = DROPPED_SAMPLES + LISTEN_SAMPLES;
    DMA1_Channel1->CCR = DMA_CCR_MINC | DMA_CCR_MSIZE_0 | DMA_CCR_PSIZE_0 | DMA_CCR_EN;
    adc->SQR1 = input << ADC_SQR1_SQ1_Pos; /* a sequence of one */
    adc->ISR = ADC_ISR_EOC | ADC_ISR_EOS | ADC_ISR_OVR;
}

/* From the start of the timer: the output rises after low_ticks, the burst
 * counts from there, then the loops go quiet. */
static uint32_t listen_after(uint32_t period_ticks) {
    return low_ticks(period_ticks) + BURST_CYCLES * period_ticks +
           BLANKING_NS * TICKS_PER_US / 1000u - DROPPED_SAMPLES * TICKS_PER_SAMPLE;
}

/* In RAM: a wait state of the flash would move the record. */
__attribute__((section(".ramfunc"), noinline, long_call)) static void
burst_then_listen(ADC_TypeDef *adc, uint32_t wait_ticks) {
    const uint32_t start = DWT->CYCCNT;
    TIM1->CR1 = TIM_CR1_OPM | TIM_CR1_CEN;
    while (DWT->CYCCNT - start < wait_ticks) {
    }
    adc->CR = ADC_COMMAND(ADC_CR_ADSTART);
}

static bool record_complete(void) {
    const uint32_t start = DWT->CYCCNT;
    while (!(DMA1->ISR & DMA_ISR_TCIF1)) {
        if (DWT->CYCCNT - start > RECORD_TIMEOUT_US * TICKS_PER_US) {
            return false;
        }
    }
    return true;
}

static void stop(ADC_TypeDef *adc) {
    if (adc->CR & ADC_CR_ADSTART) {
        adc->CR = ADC_COMMAND(ADC_CR_ADSTP);
        while (adc->CR & ADC_CR_ADSTP) {
        }
    }
    DMA1_Channel1->CCR = 0u;
    __DMB(); /* the record is in memory from here on */
}

/* ---- both ---- */

void rig_init(void) {
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN | RCC_AHB2ENR_GPIOBEN;
    (void)RCC->AHB2ENR;
    burst_init();
    listen_init();
}

bool rig_listen(uint32_t period_ticks, uint32_t row, uint32_t column, uint32_t gain,
                uint16_t *samples) {
    const column_t *heard = &columns[column];
    const bool amplified = gain > 1u;
    ADC_TypeDef *adc = amplified ? heard->amp_adc : heard->adc;

    amplify(heard, gain);
    prepare_burst(&rows[row], period_ticks);
    prepare_record(adc, amplified ? heard->amp_input : heard->input);
    delay_us(SETTLE_US);
    burst_then_listen(adc, listen_after(period_ticks));
    const bool complete = record_complete();
    stop(adc);
    for (uint32_t i = 0; i < LISTEN_SAMPLES; i++) {
        samples[i] = record[DROPPED_SAMPLES + i];
    }
    return complete;
}
