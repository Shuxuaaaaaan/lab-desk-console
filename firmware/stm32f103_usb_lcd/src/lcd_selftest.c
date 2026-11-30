#include <stdint.h>
#define REG(x) (*(volatile uint32_t *)(x))
#define RCC_APB2ENR REG(0x40021018)
#define GPIOA_CRH REG(0x40010804)
#define GPIOB_CRL REG(0x40010c00)
#define GPIOB_CRH REG(0x40010c04)
#define GPIOB_SET REG(0x40010c10)
#define GPIOB_CLR REG(0x40010c14)
#define TIM1_CR1 REG(0x40012c00)
#define TIM1_EGR REG(0x40012c14)
#define TIM1_CCMR1 REG(0x40012c18)
#define TIM1_CCER REG(0x40012c20)
#define TIM1_PSC REG(0x40012c28)
#define TIM1_ARR REG(0x40012c2c)
#define TIM1_CCR1 REG(0x40012c34)
#define TIM1_BDTR REG(0x40012c44)
#define CS (1U<<9)
#define DATA (1U<<8)
#define CLK (1U<<7)
#define PSB (1U<<6)
#define RST (1U<<5)
static void delay(volatile uint32_t n){while(n--) __asm volatile("nop");}
static void byte(uint8_t b){for(int i=0;i<8;i++){GPIOB_CLR=CLK;if(b&128)GPIOB_SET=DATA;else GPIOB_CLR=DATA;delay(150);GPIOB_SET=CLK;delay(150);b<<=1;}GPIOB_CLR=CLK;}
static void send(uint8_t b,int data){GPIOB_SET=CS;delay(200);byte(data?0xfa:0xf8);byte(b&0xf0);byte(b<<4);delay(10000);GPIOB_CLR=CS;delay(1000);}
static void print(const char *s){while(*s)send(*s++,1);}
static void pwm_init(void){GPIOA_CRH=(GPIOA_CRH&~15U)|10U;TIM1_PSC=7;TIM1_ARR=999;TIM1_CCR1=0;TIM1_CCMR1=(6U<<4)|(1U<<3);TIM1_CCER=1;TIM1_BDTR=1U<<15;TIM1_EGR=1;TIM1_CR1=(1U<<7)|1U;}
void Reset_Handler(void){RCC_APB2ENR|=(1U<<2)|(1U<<3)|(1U<<11);GPIOB_CLR=CS|DATA|CLK|PSB|RST;GPIOB_CRL=(GPIOB_CRL&~0xfff00000U)|0x22200000U;GPIOB_CRH=(GPIOB_CRH&~0xffU)|0x22U;pwm_init();delay(300000);GPIOB_SET=RST;delay(300000);send(0x30,0);send(0x30,0);send(0x0c,0);send(1,0);delay(100000);send(0x80,0);print("STM32 LCD TEST");send(0x90,0);print("BACKLIGHT PWM");while(1){for(unsigned i=0;i<=1000;i+=5){TIM1_CCR1=i;delay(12000);}for(int i=1000;i>=0;i-=5){TIM1_CCR1=(uint32_t)i;delay(12000);}}}
__attribute__((section(".vectors"),used)) const uintptr_t vectors[]={0x20005000,(uintptr_t)Reset_Handler};
