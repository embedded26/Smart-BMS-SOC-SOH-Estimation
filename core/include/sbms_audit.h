/*
 * sbms_audit - lets a pack check its own SOC band and widen it when it is wrong.
 *
 * Between two full charges the net charge must be zero, which exposes the
 * current-sensor offset. A rest near empty gives the capacity. Together they
 * tell, in hindsight, what the SOC was during the trip. The largest error in
 * units of sigma then moves the band by one small step.
 *
 * C99, single precision, no heap. One sbms_audit_t per cell. Keep it in
 * non-volatile memory, or at least `log_score` and `capacity_ah`.
 */
#ifndef SBMS_AUDIT_H
#define SBMS_AUDIT_H

#include "sbms.h"

#ifdef __cplusplus
extern "C" {
#endif

#define SBMS_AUDIT_POINTS 32

typedef struct {
    float band;             /* SOC band calibrated on the fleet, in sigma     */
    float score;            /* the same quantile of the audited score. It is
                               higher because the audit is not perfect either  */
    float miss_rate;        /* wanted share of trips that leave the band      */
    float step;             /* how fast the band moves, per trip, in log units */
    float max_score;        /* limit of the audited score's quantile          */
    float min_rest_temp_c;  /* colder rests do not relax in minutes           */
    float max_rest_soc;     /* above this, a rest says little about capacity  */
    float max_offset_a;     /* a sensor offset beyond this is not credible, so
                               one of the two charges was not full            */
} sbms_audit_config_t;

typedef enum {
    SBMS_AUDIT_INSIDE = 0,  /* audited, the trip stayed inside               */
    SBMS_AUDIT_OUTSIDE,     /* audited, the trip left the band               */
    SBMS_AUDIT_NO_TRIP,     /* nothing was logged since the last full charge */
    SBMS_AUDIT_NO_CAPACITY, /* no usable rest seen yet                       */
    SBMS_AUDIT_UNBALANCED,  /* the two full charges do not match             */
    SBMS_AUDIT_TOO_LONG     /* 49 days or more since the last full charge    */
} sbms_audit_result_t;

typedef struct {
    float ah, soc, sigma;
    uint32_t ms;
} sbms_audit_point_t;

typedef struct {
    sbms_audit_config_t cfg;
    float log_score;       /* current quantile of the audited score          */
    float capacity_ah;     /* from the last usable rest, 0 if none           */
    float current_offset_a;/* found at the last full charge                  */
    float last_score;      /* of the last audited trip                       */
    float ah, ah_carry;    /* charge since full, compensated summation       */
    uint32_t ms;           /* time since full, stops at 49 days              */
    float rest_ah, rest_soc;
    uint32_t rest_ms;      /* 0 if there was no usable rest                  */
    uint32_t period_ms, due_ms;
    int32_t n;
    sbms_audit_point_t log[SBMS_AUDIT_POINTS];
} sbms_audit_t;

/* `band` and `score` come from the calibration of the cell type. */
void sbms_audit_default_config(sbms_audit_config_t *cfg, float band,
                               float score);

/* Call at a full charge. */
sbms_status_t sbms_audit_init(sbms_audit_t *a, const sbms_audit_config_t *cfg);

/* Every sample, charging included, whether or not the estimator runs. */
void sbms_audit_count(sbms_audit_t *a, float current_a, float dt_s);

/* After sbms_audit_count, with the estimator's current output. */
void sbms_audit_log(sbms_audit_t *a, float soc, float soc_sigma);

/* When the cell has rested, ten minutes or more. Ignored if not usable. */
void sbms_audit_rest(sbms_audit_t *a, const sbms_model_t *m, float voltage_v,
                     float temp_c);

/* At the next full charge. Judges the trip and starts the next one. */
sbms_audit_result_t sbms_audit_full(sbms_audit_t *a);

/* Multiplier to use as sbms_config_t.soc_band from now on. */
float sbms_audit_band(const sbms_audit_t *a);

#ifdef __cplusplus
}
#endif
#endif
