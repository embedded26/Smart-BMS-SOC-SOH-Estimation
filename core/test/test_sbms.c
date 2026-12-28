/* Unit tests that need nothing but a C compiler. Also run on Cortex-M. */
#include "sbms.h"
#include "sbms_audit.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

static int failures;
static int checks;

#define CHECK(cond)                                                \
    do {                                                           \
        checks++;                                                  \
        if (!(cond)) {                                             \
            failures++;                                            \
            printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #cond); \
        }                                                          \
    } while (0)

/* A made-up cell: straight-line OCV from 3.0 V to 4.2 V. */
static const float TEMP[2] = {0.0f, 25.0f};
static const float OCV[2 * 3] = {3.0f, 3.6f, 4.2f, 3.0f, 3.6f, 4.2f};
static const float R0[2 * 2] = {0.06f, 0.06f, 0.03f, 0.03f};
static const float R1[2 * 2] = {0.04f, 0.04f, 0.02f, 0.02f};
static const float R2[2 * 2] = {0.02f, 0.02f, 0.01f, 0.01f};
static const float SIGMA[2 * 2] = {0.02f, 0.02f, 0.01f, 0.01f};
static const float TAU1[2] = {10.0f, 10.0f};
static const float TAU2[2] = {200.0f, 200.0f};
static const float I0[2] = {5.0f, 50.0f};

static const sbms_model_t MODEL = {3.0f, 2,  3,     2,    TEMP, OCV, R0,
                                   R1,   R2, SIGMA, TAU1, TAU2, I0};

static sbms_config_t config(void)
{
    sbms_config_t c;
    sbms_default_config(&c);
    return c;
}

static void test_rejects_bad_arguments(void)
{
    sbms_t e;
    sbms_config_t c = config();
    CHECK(sbms_init(NULL, &MODEL, &c, 1.0f, 0.0f, 3.0f) == SBMS_BAD_ARGUMENT);
    CHECK(sbms_init(&e, NULL, &c, 1.0f, 0.0f, 3.0f) == SBMS_BAD_ARGUMENT);
    CHECK(sbms_init(&e, &MODEL, &c, NAN, 0.0f, 3.0f) == SBMS_BAD_ARGUMENT);
    CHECK(sbms_init(&e, &MODEL, &c, 1.0f, -1.0f, 3.0f) == SBMS_BAD_ARGUMENT);
    c.sigma_voltage_noise = 0.0f;
    CHECK(sbms_init(&e, &MODEL, &c, 1.0f, 0.0f, 3.0f) == SBMS_BAD_ARGUMENT);
    c = config();
    sbms_model_t broken = MODEL;
    const float unsorted[2] = {25.0f, 0.0f};
    broken.temp_c = unsorted;
    CHECK(sbms_init(&e, &broken, &c, 1.0f, 0.0f, 3.0f) == SBMS_BAD_ARGUMENT);
}

static void test_ocv_round_trip(void)
{
    for (int i = 1; i < 20; i++) {
        const float z = (float)i / 20.0f;
        const float v = sbms_ocv(&MODEL, z, 10.0f, NULL);
        CHECK(fabsf(sbms_soc_from_ocv(&MODEL, v, 10.0f) - z) < 1e-4f);
    }
}

/* A wrong starting SOC must be corrected, and the band must admit it. */
static void test_recovers_from_wrong_start(void)
{
    sbms_t e;
    sbms_estimate_t o;
    const sbms_config_t c = config();
    CHECK(sbms_init(&e, &MODEL, &c, 0.9f, 0.3f, 3.0f) == SBMS_OK);
    const float v = sbms_ocv(&MODEL, 0.5f, 25.0f, NULL);
    for (int i = 0; i < 600; i++) {
        CHECK(sbms_step(&e, 0.0f, v, 25.0f, 1.0f) == SBMS_OK);
    }
    sbms_get(&e, &o);
    CHECK(fabsf(o.soc - 0.5f) < 0.02f);
    CHECK(o.soc_low < 0.5f && o.soc_high > 0.5f);
}

/* An hour at rest repeats one voltage-model error 3600 times. */
static void test_rest_does_not_create_confidence(void)
{
    sbms_t e;
    sbms_estimate_t first;
    sbms_estimate_t last;
    const sbms_config_t c = config();
    const float v = sbms_ocv(&MODEL, 0.5f, 25.0f, NULL);
    CHECK(sbms_init_from_rest(&e, &MODEL, &c, v, 25.0f, 0.0f) == SBMS_OK);
    sbms_get(&e, &first);
    for (int i = 0; i < 3600; i++) {
        (void)sbms_step(&e, 0.0f, v, 25.0f, 1.0f);
    }
    sbms_get(&e, &last);
    const float floor_sigma = 0.010f / 1.2f; /* sigma_v / OCV slope */
    CHECK(last.soc_sigma > 0.95f * floor_sigma);
    CHECK(last.soc_sigma <= first.soc_sigma * 1.05f);
    CHECK(last.dominant == SBMS_CAUSE_VOLTAGE_MODEL);
}

static void test_shares_sum_to_one(void)
{
    sbms_t e;
    sbms_estimate_t o;
    const sbms_config_t c = config();
    CHECK(sbms_init(&e, &MODEL, &c, 0.95f, 0.05f, 3.0f) == SBMS_OK);
    for (int i = 0; i < 5000; i++) {
        const float amp = (i / 40) % 3 == 0 ? -6.0f : 1.0f;
        (void)sbms_step(&e, amp, 3.7f, 10.0f, 1.0f);
        if (i % 500 == 0) {
            sbms_get(&e, &o);
            float sum = 0.0f;
            for (int k = 0; k < SBMS_CAUSE_COUNT; k++) {
                CHECK(o.share[k] >= 0.0f);
                sum += o.share[k];
            }
            CHECK(fabsf(sum - 1.0f) < 1e-5f);
        }
    }
}

/* 10 mA at 10 Hz: one step is about the resolution of a float near 1. */
static void test_small_current_is_not_lost(void)
{
    sbms_t e;
    const sbms_config_t c = config();
    CHECK(sbms_init(&e, &MODEL, &c, 1.0f, 0.0f, 3.0f) == SBMS_OK);
    for (int i = 0; i < 360000; i++) { /* 10 h, no usable voltage */
        (void)sbms_step(&e, -0.010f, 0.0f, 25.0f, 0.1f);
    }
    CHECK(fabsf(e.x[SBMS_Z] - (1.0f - 0.1f / 3.0f)) < 2e-5f);
    CHECK(e.coasted == 360000u);
}

static void test_bad_samples_do_no_harm(void)
{
    sbms_t e;
    sbms_t copy;
    const sbms_config_t c = config();
    CHECK(sbms_init(&e, &MODEL, &c, 0.5f, 0.05f, 3.0f) == SBMS_OK);
    (void)sbms_step(&e, -1.0f, 3.55f, 25.0f, 1.0f);
    memcpy(&copy, &e, sizeof e);
    CHECK(sbms_step(&e, NAN, 3.55f, 25.0f, 1.0f) == SBMS_REJECTED);
    CHECK(sbms_step(&e, INFINITY, 3.55f, 25.0f, 1.0f) == SBMS_REJECTED);
    CHECK(sbms_step(&e, -1.0f, 3.55f, NAN, 1.0f) == SBMS_REJECTED);
    CHECK(sbms_step(&e, -1.0f, 3.55f, 25.0f, 0.0f) == SBMS_REJECTED);
    CHECK(sbms_step(&e, -1.0f, 3.55f, 25.0f, -1.0f) == SBMS_REJECTED);
    CHECK(memcmp(&copy, &e, sizeof e) == 0);
    CHECK(sbms_step(&e, -1.0f, NAN, 25.0f, 1.0f) == SBMS_COASTED);
    CHECK(sbms_step(&e, -1.0f, 0.0f, 25.0f, 1.0f) == SBMS_COASTED);
    CHECK(e.coasted == 2u);
    CHECK(sbms_step(&e, -1.0f, 3.55f, 25.0f, 1.0f) == SBMS_OK);
    CHECK(e.coasted == 0u);
}

/* Extreme but legal input must never produce NaN or negative variance. */
static void test_stays_finite_under_abuse(void)
{
    sbms_t e;
    sbms_estimate_t o;
    const sbms_config_t c = config();
    uint32_t r = 12345u;
    bool valid = true;
    CHECK(sbms_init(&e, &MODEL, &c, 0.5f, 0.5f, 3.0f) == SBMS_OK);
    for (int i = 0; i < 20000 && valid; i++) {
        float u[4];
        for (int k = 0; k < 4; k++) {
            r = r * 1664525u + 1013904223u;
            u[k] = (float)(r >> 8) / 16777216.0f;
        }
        (void)sbms_step(&e, 200.0f * (u[0] - 0.5f), 1.0f + 4.5f * u[1],
                        -50.0f + 150.0f * u[2], 0.01f + 100.0f * u[3]);
        sbms_get(&e, &o);
        valid = isfinite(o.soc) && isfinite(o.soc_sigma) &&
                isfinite(o.capacity_ah) && isfinite(o.nis) &&
                o.soc_low <= o.soc && o.soc <= o.soc_high &&
                o.capacity_low_ah <= o.capacity_ah &&
                o.capacity_ah <= o.capacity_high_ah;
    }
    CHECK(valid);
}

/* One made-up trip for the audit: full, 2 h at -1.2 A, rest, charge at 1.2 A.
 * The sensor reads `offset` too much and the estimate is `error` too high. */
static sbms_audit_result_t audited_trip(sbms_audit_t *a, float offset,
                                        float error, float rest_temp)
{
    for (int i = 1; i <= 7200; i++) {
        sbms_audit_count(a, -1.2f + offset, 1.0f);
        sbms_audit_log(a, 1.0f - 0.8f * (float)i / 7200.0f + error, 0.01f);
    }
    sbms_audit_rest(a, &MODEL, 3.24f, rest_temp); /* OCV at 20 % */
    sbms_audit_count(a, 1.2f + offset, 7200.0f);
    return sbms_audit_full(a);
}

static void start_audit(sbms_audit_t *a)
{
    sbms_audit_config_t c;
    sbms_audit_default_config(&c, 2.0f, 2.5f);
    CHECK(sbms_audit_init(a, &c) == SBMS_OK);
}

static void test_audit_finds_offset_capacity_and_error(void)
{
    sbms_audit_t a;
    start_audit(&a);
    CHECK(fabsf(sbms_audit_band(&a) - 2.0f) < 1e-5f);
    CHECK(audited_trip(&a, 0.05f, 0.02f, 25.0f) == SBMS_AUDIT_INSIDE);
    CHECK(fabsf(a.current_offset_a - 0.05f) < 1e-3f);
    CHECK(fabsf(a.capacity_ah - 3.0f) < 0.01f);
    CHECK(fabsf(a.last_score - 2.0f) < 0.1f);
}

static void test_audit_band_moves_and_has_limits(void)
{
    sbms_audit_t a;
    start_audit(&a);
    CHECK(audited_trip(&a, 0.0f, 0.03f, 25.0f) == SBMS_AUDIT_OUTSIDE);
    CHECK(fabsf(a.log_score - logf(2.5f) - 0.18f) < 1e-4f);
    const float wider = sbms_audit_band(&a);
    CHECK(wider > 2.0f);
    CHECK(audited_trip(&a, 0.0f, 0.0f, 25.0f) == SBMS_AUDIT_INSIDE);
    CHECK(sbms_audit_band(&a) < wider);
    for (int i = 0; i < 40; i++) {
        (void)audited_trip(&a, 0.0f, 0.0f, 25.0f);
    }
    CHECK(fabsf(sbms_audit_band(&a) - 2.0f) < 1e-3f);
    for (int i = 0; i < 40; i++) {
        (void)audited_trip(&a, 0.0f, 0.9f, 25.0f);
    }
    CHECK(expf(a.log_score) <= 25.01f);
}

static void test_audit_refuses_what_it_cannot_judge(void)
{
    sbms_audit_t a;
    start_audit(&a);
    CHECK(sbms_audit_full(&a) == SBMS_AUDIT_NO_TRIP);
    CHECK(audited_trip(&a, 0.0f, 0.5f, -20.0f) == SBMS_AUDIT_NO_CAPACITY);
    for (int i = 0; i < 3600; i++) {
        sbms_audit_count(&a, -1.2f, 1.0f);
        sbms_audit_log(&a, 0.9f, 0.01f);
    }
    CHECK(sbms_audit_full(&a) == SBMS_AUDIT_UNBALANCED);
    sbms_audit_count(&a, NAN, 1.0f);
    sbms_audit_count(&a, 1.0f, -1.0f);
    CHECK(a.ms == 0u && a.ah == 0.0f);
    CHECK(fabsf(sbms_audit_band(&a) - 2.0f) < 1e-5f);
    sbms_audit_config_t bad = a.cfg;
    bad.miss_rate = 1.0f;
    CHECK(sbms_audit_init(&a, &bad) == SBMS_BAD_ARGUMENT);
}

/* A week-long trip must still fit, evenly spread and from start to end. */
static void test_audit_log_spreads_over_any_trip(void)
{
    sbms_audit_t a;
    start_audit(&a);
    for (int i = 0; i < 7 * 24 * 60; i++) {
        sbms_audit_count(&a, -0.01f, 60.0f);
        sbms_audit_log(&a, 0.5f, 0.01f);
    }
    CHECK(a.n > SBMS_AUDIT_POINTS / 2 - 1 && a.n <= SBMS_AUDIT_POINTS);
    CHECK(a.log[0].ms < a.ms / 10u);
    CHECK(a.log[a.n - 1].ms > a.ms - a.ms / 10u);
    CHECK(fabsf(a.ah + 1.68f) < 1e-4f);
}

int main(void)
{
    test_rejects_bad_arguments();
    test_ocv_round_trip();
    test_recovers_from_wrong_start();
    test_rest_does_not_create_confidence();
    test_shares_sum_to_one();
    test_small_current_is_not_lost();
    test_bad_samples_do_no_harm();
    test_stays_finite_under_abuse();
    test_audit_finds_offset_capacity_and_error();
    test_audit_band_moves_and_has_limits();
    test_audit_refuses_what_it_cannot_judge();
    test_audit_log_spreads_over_any_trip();
    printf("%d checks, %d failures\n", checks, failures);
    return failures != 0;
}
