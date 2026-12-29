/*
 * Lets the tests run on a Nucleo-F446RE: printf goes to USART2 (PA2, 115200 baud
 * 8N1), which the board's debugger shows as a USB serial port. The clocks stay as
 * they are after reset: 16 MHz from the internal oscillator.
 */
#include <stdint.h>
#include <sys/types.h>

#define RCC_AHB1ENR (*(volatile uint32_t *)0x40023830u)
#define RCC_APB1ENR (*(volatile uint32_t *)0x40023840u)
#define GPIOA_MODER (*(volatile uint32_t *)0x40020000u)
#define GPIOA_AFRL (*(volatile uint32_t *)0x40020020u)
#define USART2_SR (*(volatile uint32_t *)0x40004400u)
#define USART2_DR (*(volatile uint32_t *)0x40004404u)
#define USART2_BRR (*(volatile uint32_t *)0x40004408u)
#define USART2_CR1 (*(volatile uint32_t *)0x4000440Cu)
#define USART_SR_TC (1u << 6)
#define USART_SR_TXE (1u << 7)

void initialise_monitor_handles(void);
ssize_t _write(int file, const void *data, size_t length);
int _isatty(int file);
void _exit(int status) __attribute__((noreturn));

/* The start-up code calls this before main(). */
void initialise_monitor_handles(void)
{
    RCC_AHB1ENR |= 1u << 0;
    RCC_APB1ENR |= 1u << 17;
    (void)RCC_APB1ENR; /* wait until the clocks are on */
    GPIOA_AFRL = (GPIOA_AFRL & ~(0xFu << 8)) | (7u << 8);
    GPIOA_MODER = (GPIOA_MODER & ~(3u << 4)) | (2u << 4);
    USART2_BRR = (16000000u + 57600u) / 115200u;
    USART2_CR1 = (1u << 13) | (1u << 3);
}

ssize_t _write(int file, const void *data, size_t length)
{
    const uint8_t *bytes = data;

    (void)file;
    for (size_t i = 0u; i < length; i++) {
        while ((USART2_SR & USART_SR_TXE) == 0u) {
        }
        USART2_DR = bytes[i];
    }
    return (ssize_t)length;
}

/* A terminal, so that every line is sent when it is complete. */
int _isatty(int file)
{
    (void)file;
    return 1;
}

/* The fault handler ends here too, with status 99. */
void _exit(int status)
{
    char line[] = "exit status 00\n";

    line[12] = (char)('0' + (status / 10) % 10);
    line[13] = (char)('0' + status % 10);
    (void)_write(1, line, sizeof line - 1u);
    while ((USART2_SR & USART_SR_TC) == 0u) {
    }
    for (;;) {
    }
}
