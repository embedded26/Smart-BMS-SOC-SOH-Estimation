/* Minimal start-up code for running the tests on an emulated or real Cortex-M4. */
#include <stdint.h>
#include <stdlib.h>

extern uint32_t data_load, data_start, data_end, bss_start, bss_end, stack_top;
extern void initialise_monitor_handles(void);
extern int main(void);

void reset_handler(void);
void fault_handler(void);

#define CPACR (*(volatile uint32_t *)0xE000ED88u)

void reset_handler(void)
{
    CPACR |= 0xFu << 20; /* enable the FPU before any float is touched */
    __asm volatile("dsb\n isb");
    const uint32_t *from = &data_load;
    for (uint32_t *to = &data_start; to < &data_end;) {
        *to++ = *from++;
    }
    for (uint32_t *to = &bss_start; to < &bss_end;) {
        *to++ = 0u;
    }
    initialise_monitor_handles();
    exit(main());
}

void fault_handler(void)
{
    _Exit(99); /* make a crash visible as a failed test */
}

typedef void (*vector_t)(void);

/* The first word is the initial stack pointer, not a function. */
struct vectors {
    uint32_t *stack;
    vector_t handler[15];
};

__attribute__((section(".vectors"), used)) static const struct vectors table = {
    &stack_top,
    {reset_handler, fault_handler, fault_handler, fault_handler, fault_handler,
     fault_handler, 0, 0, 0, 0, fault_handler, fault_handler, 0, fault_handler,
     fault_handler}};
