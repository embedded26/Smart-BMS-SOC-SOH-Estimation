#include "sbms_audit.h"

#include <math.h>
#include <stddef.h>
#include <string.h>

#define FIRST_PERIOD_MS 60000u
#define MS_PER_HOUR 3.6e6f
#define CURRENT_ABS_MAX 1000.0f
#define DT_MAX_S 1.0e6f
#define TOO_LONG_MS UINT32_MAX /* 49 days: the time stops there */

static uint32_t add_ms(uint32_t a, uint32_t b)
{
    return b < TOO_LONG_MS - a ? a + b : TOO_LONG_MS;
}

void sbms_audit_default_config(sbms_audit_config_t *cfg, float band,
                               float score)
{
    cfg->band = band;
    cfg->score = score;
    cfg->miss_rate = 0.10f;
    cfg->step = 0.20f;
    cfg->max_score = 10.0f * score;
    cfg->min_rest_temp_c = -3.0f;
    cfg->max_rest_soc = 0.30f;
    cfg->max_offset_a = 0.12f;
}

static bool positive(float x)
{
    return isfinite(x) && x > 0.0f;
}

static void start_trip(sbms_audit_t *a)
{
    a->ah = 0.0f;
    a->ah_carry = 0.0f;
    a->ms = 0u;
    a->rest_ms = 0u;
    a->period_ms = FIRST_PERIOD_MS;
    a->due_ms = 0u;
    a->n = 0;
}

sbms_status_t sbms_audit_init(sbms_audit_t *a, const sbms_audit_config_t *cfg)
{
    if (a == NULL || cfg == NULL || !positive(cfg->band) ||
        !positive(cfg->score) || !positive(cfg->miss_rate) ||
        !(cfg->miss_rate < 1.0f) || !positive(cfg->step) ||
        !isfinite(cfg->max_score) || cfg->max_score < cfg->score ||
        !positive(cfg->max_offset_a) || !(cfg->max_rest_soc < 1.0f)) {
        return SBMS_BAD_ARGUMENT;
    }
    const sbms_audit_config_t copy = *cfg; /* cfg may be &a->cfg */
    memset(a, 0, sizeof *a);
    a->cfg = copy;
    a->log_score = logf(cfg->score);
    start_trip(a);
    return SBMS_OK;
}

void sbms_audit_count(sbms_audit_t *a, float current_a, float dt_s)
{
    if (!(fabsf(current_a) <= CURRENT_ABS_MAX) || !positive(dt_s) ||
        dt_s > DT_MAX_S) {
        return;
    }
    const float add = current_a * dt_s / 3600.0f - a->ah_carry;
    const float sum = a->ah + add;
    a->ah_carry = (sum - a->ah) - add;
    a->ah = sum;
    a->ms = add_ms(a->ms, (uint32_t)(dt_s * 1000.0f + 0.5f));
}

/* A fixed number of points for a trip of any length: when the log is full,
 * drop every other point and log half as often. */
void sbms_audit_log(sbms_audit_t *a, float soc, float soc_sigma)
{
    if (a->ms == TOO_LONG_MS) {
        return;
    }
    if (a->n == 0 && a->due_ms == 0u) {
        a->due_ms = add_ms(a->ms, a->period_ms);
    }
    if (a->ms < a->due_ms || !isfinite(soc) || !positive(soc_sigma)) {
        return;
    }
    if (a->n == SBMS_AUDIT_POINTS) {
        a->n /= 2;
        for (int32_t k = 0; k < a->n; k++) {
            a->log[k] = a->log[2 * k + 1];
        }
        a->period_ms *= 2u;
    }
    const sbms_audit_point_t p = {a->ah, soc, soc_sigma, a->ms};
    a->log[a->n++] = p;
    a->due_ms = add_ms(a->ms, a->period_ms);
}

void sbms_audit_rest(sbms_audit_t *a, const sbms_model_t *m, float voltage_v,
                     float temp_c)
{
    /* A loose sense wire reads 0 V, which would pass for an empty cell. */
    if (!(temp_c >= a->cfg.min_rest_temp_c) ||
        !sbms_rest_usable(m, voltage_v, temp_c)) {
        return;
    }
    const float soc = sbms_soc_from_ocv(m, voltage_v, temp_c);
    if (soc <= a->cfg.max_rest_soc) {
        a->rest_soc = soc;
        a->rest_ah = a->ah;
        a->rest_ms = a->ms;
    }
}

static float corrected(const sbms_audit_t *a, float ah, uint32_t ms)
{
    return ah - a->current_offset_a * ((float)ms / MS_PER_HOUR);
}

static sbms_audit_result_t judge(sbms_audit_t *a)
{
    if (a->n == 0 || a->ms == 0u) {
        return SBMS_AUDIT_NO_TRIP;
    }
    if (a->ms == TOO_LONG_MS) {
        return SBMS_AUDIT_TOO_LONG;
    }
    const float offset = a->ah / ((float)a->ms / MS_PER_HOUR);
    if (!(fabsf(offset) <= a->cfg.max_offset_a)) {
        return SBMS_AUDIT_UNBALANCED;
    }
    a->current_offset_a = offset;
    if (a->rest_ms != 0u) {
        const float used = -corrected(a, a->rest_ah, a->rest_ms);
        if (used > 0.0f) {
            a->capacity_ah = used / (1.0f - a->rest_soc);
        }
    }
    if (!positive(a->capacity_ah)) {
        return SBMS_AUDIT_NO_CAPACITY;
    }
    float worst = 0.0f;
    for (int32_t k = 0; k < a->n; k++) {
        const sbms_audit_point_t *p = &a->log[k];
        const float soc = 1.0f + corrected(a, p->ah, p->ms) / a->capacity_ah;
        worst = fmaxf(worst, fabsf(p->soc - soc) / p->sigma);
    }
    a->last_score = worst;
    const bool miss = worst > expf(a->log_score);
    /* Quantile tracking. Never below the fleet's value: a run of easy trips
     * must not unlearn what the fleet saw in harder ones. */
    a->log_score += a->cfg.step * ((miss ? 1.0f : 0.0f) - a->cfg.miss_rate);
    a->log_score = fminf(fmaxf(a->log_score, logf(a->cfg.score)),
                         logf(a->cfg.max_score));
    return miss ? SBMS_AUDIT_OUTSIDE : SBMS_AUDIT_INSIDE;
}

sbms_audit_result_t sbms_audit_full(sbms_audit_t *a)
{
    const sbms_audit_result_t result = judge(a);
    start_trip(a);
    return result;
}

/* The audit's own error adds to the score in quadrature. The part that was
 * there in the fleet is taken out again. */
float sbms_audit_band(const sbms_audit_t *a)
{
    const float now = expf(a->log_score);
    const float extra = now * now - a->cfg.score * a->cfg.score;
    return sqrtf(a->cfg.band * a->cfg.band + fmaxf(extra, 0.0f));
}
