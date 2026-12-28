/*
 * Runs a fixed two-hour load through the fitted LG model and prints the result.
 * Built for the host and for Cortex-M4; `make qemu` compares the two outputs.
 */
#include "lg_hg2.h"
#include "sbms.h"

#include <stddef.h>
#include <stdio.h>

#define STEPS 7200

#ifdef __arm__
#define SYST_CSR (*(volatile uint32_t *)0xE000E010u)
#define SYST_RVR (*(volatile uint32_t *)0xE000E014u)
#define SYST_CVR (*(volatile uint32_t *)0xE000E018u)
#endif

int main(void)
{
    static sbms_t cell;
    sbms_config_t cfg;
    sbms_estimate_t out;
    uint32_t r = 1u;
    uint32_t ticks = 0u;

    sbms_default_config(&cfg);
    cfg.soc_band = LG_HG2_SOC_BAND;
    cfg.capacity_band = LG_HG2_CAPACITY_BAND;
    if (sbms_init(&cell, &lg_hg2_model, &cfg, 0.95f, 0.05f, 2.8f) != SBMS_OK) {
        return 1;
    }
#ifdef __arm__
    SYST_RVR = 0x00FFFFFFu;
    SYST_CVR = 0u;
    SYST_CSR = 5u; /* processor clock, no interrupt */
#endif
    /* A stand-in cell near the model at 20 degC, with 10 % less capacity than
     * the filter is told and a resistance that is a little off. */
    float soc = 0.93f;
    float current = 0.0f;
    float fast = 0.0f;
    float slow = 0.0f;
    for (int k = 0; k < STEPS; k++) {
        if (k % 10 == 0) {
            r = r * 1664525u + 1013904223u;
            current = -4.0f + 5.5f * ((float)(r >> 16) / 65536.0f);
        }
        soc += current / 3600.0f / 2.55f;
        fast += (0.022f * current - fast) / 40.0f;
        slow += (0.012f * current - slow) / 1280.0f;
        const float volts = sbms_ocv(&lg_hg2_model, soc, 20.0f, NULL) +
                            0.022f * current + fast + slow;
#ifdef __arm__
        const uint32_t before = SYST_CVR;
#endif
        (void)sbms_step(&cell, current, volts, 20.0f, 1.0f);
#ifdef __arm__
        ticks += (before - SYST_CVR) & 0x00FFFFFFu;
#endif
        if ((k + 1) % 1200 == 0) {
            sbms_get(&cell, &out);
            printf("%5d s  true %.4f  soc %.4f [%.4f, %.4f]  cap %.3f Ah  "
                   "mostly %s\n",
                   k + 1, (double)soc, (double)out.soc, (double)out.soc_low,
                   (double)out.soc_high, (double)out.capacity_ah,
                   sbms_cause_name(out.dominant));
        }
    }
    if (ticks != 0u) {
        fprintf(stderr, "systick ticks per step: %.1f\n",
                (double)ticks / STEPS);
    }
    return 0;
}
