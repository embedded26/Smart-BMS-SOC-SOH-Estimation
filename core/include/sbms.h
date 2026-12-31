/*
 * sbms - state of charge and capacity of one lithium-ion cell, with an
 * uncertainty that is broken down by cause.
 *
 * C99, single precision, no heap, no global state. One sbms_t per cell.
 * The mathematics is described in docs/design.md.
 *
 * Sign convention: current is positive while charging.
 */
#ifndef SBMS_H
#define SBMS_H

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* State vector layout. */
enum {
    SBMS_Z = 0,  /* state of charge, 0..1                             */
    SBMS_V1,     /* fast polarisation voltage, V                      */
    SBMS_V2,     /* slow polarisation voltage, V                      */
    SBMS_RHO,    /* log of the resistance multiplier                  */
    SBMS_KAPPA,  /* nominal capacity / actual capacity                */
    SBMS_NX
};

/* Causes of uncertainty. Their variances add up to the total. */
typedef enum {
    SBMS_CAUSE_INITIAL_SOC = 0,
    SBMS_CAUSE_CAPACITY,
    SBMS_CAUSE_CURRENT_OFFSET,
    SBMS_CAUSE_CURRENT_GAIN,
    SBMS_CAUSE_VOLTAGE_MODEL,
    SBMS_CAUSE_NOISE,
    SBMS_CAUSE_COUNT
} sbms_cause_t;

/* The first four causes are one random constant each. */
#define SBMS_CONST_CAUSES 4

typedef enum {
    SBMS_OK = 0,
    SBMS_COASTED,   /* voltage not used: impossible, an outlier, or the
                       temperature is unusable or too far outside the table.
                       Current was integrated                             */
    SBMS_REJECTED,  /* current unusable: the band was widened by what may
                       have flowed. Or dt unusable: nothing was updated   */
    SBMS_BAD_ARGUMENT,
    SBMS_OUT_OF_MODEL /* start refused: the cell model does not reach there */
} sbms_status_t;

/*
 * How far the temperature may leave the model's table, in degC. Up to
 * SBMS_TEMP_MARGIN the end row is used as it is. From there the voltage error
 * is widened, and beyond SBMS_TEMP_LIMIT voltage is not used at all.
 */
#define SBMS_TEMP_MARGIN 5.0f
#define SBMS_TEMP_LIMIT 15.0f

/*
 * Cell model. Tables are row-major [temperature][soc]; the SOC axis is
 * uniform from 0 to 1. The struct only points at the tables, so they can stay
 * in flash.
 */
typedef struct {
    float q_nominal_ah;
    int32_t n_temp;
    int32_t n_ocv;           /* SOC points in ocv                         */
    int32_t n_par;           /* SOC points in every other table           */
    const float *temp_c;     /* [n_temp], ascending                       */
    const float *ocv_v;      /* [n_temp][n_ocv], strictly increasing      */
    const float *r0_ohm;     /* [n_temp][n_par]                           */
    const float *r1_ohm;     /* [n_temp][n_par]                           */
    const float *r2_ohm;     /* [n_temp][n_par]                           */
    const float *sigma_v;    /* [n_temp][n_par] voltage-model error, V    */
    const float *tau1_s;     /* [n_temp]                                  */
    const float *tau2_s;     /* [n_temp]                                  */
    const float *i0_a;       /* [n_temp] current where R1 starts to fall  */
} sbms_model_t;

/* What is known about the sensors and the cell before the first sample. */
typedef struct {
    float sigma_capacity;        /* relative                              */
    float sigma_current_offset;  /* A                                     */
    float sigma_current_gain;    /* relative                              */
    float sigma_voltage_offset;  /* V, added to the voltage-model error   */
    float sigma_voltage_noise;   /* V per sample. Mostly fast model error,
                                    far above the ADC noise               */
    float sigma_rho;             /* initial, log resistance               */
    float walk_rho;              /* per sqrt(hour)                        */
    float walk_kappa;            /* per sqrt(hour)                        */
    float polarisation_error;    /* of each polarisation voltage, as a
                                    fraction of its steady-state value    */
    float prior_current_a;       /* typical current just before the start;
                                    0 if the cell is known to be rested   */
    float load_error;            /* fast model error as a fraction of the
                                    voltage drop under load               */
    float model_error_length;    /* SOC change that decorrelates the
                                    voltage-model error                   */
    float missing_current_c;     /* typical current while its reading is
                                    unusable, in multiples of the nominal
                                    capacity per hour                     */
    float outlier_sigma;         /* a voltage further off than this is not used
                                    until it has lasted; 0 switches it off */
    float soc_band;              /* calibrated multiplier for the SOC band */
    float capacity_band;         /* calibrated multiplier for capacity    */
} sbms_config_t;

typedef struct {
    float x[SBMS_NX];
    float z_carry;                             /* compensated summation    */
    float s[SBMS_CONST_CAUSES][SBMS_NX];       /* one vector per constant  */
    float b_cov[SBMS_NX][SBMS_NX];             /* voltage-model part       */
    float b_cross[SBMS_NX];                    /* cov(state error, beta)   */
    float n_cov[SBMS_NX][SBMS_NX];             /* white-noise part         */
    float nis;                                 /* smoothed surprise, ~<=1  */
    uint32_t coasted;                          /* consecutive samples      */
    uint32_t started;
    uint32_t reopened;                         /* times the band was reset */
    float temp_c;                              /* last usable temperature  */
    const sbms_model_t *model;
    sbms_config_t cfg;
} sbms_t;

typedef struct {
    float soc, soc_sigma, soc_low, soc_high;
    float capacity_ah, capacity_low_ah, capacity_high_ah;
    float capacity_sigma;                      /* relative                 */
    float resistance_scale;
    float share[SBMS_CAUSE_COUNT];             /* of SOC variance, sum = 1 */
    sbms_cause_t dominant;
    float nis;
    uint32_t coasted;
    uint32_t reopened;
} sbms_estimate_t;

/*
 * Filter settings as tuned in docs/results.md. Replace the sigma_current_* and
 * sigma_voltage_offset values with the limits of your own sensor.
 */
void sbms_default_config(sbms_config_t *cfg);

/*
 * Start from a known SOC. capacity_ah <= 0 means "use the nominal capacity".
 * The model must outlive the estimator.
 */
sbms_status_t sbms_init(sbms_t *e, const sbms_model_t *model,
                        const sbms_config_t *cfg, float soc, float soc_sigma,
                        float capacity_ah);

/*
 * Start from a rested terminal voltage. The SOC uncertainty then follows from
 * the voltage-model error and the slope of the OCV curve. A voltage slightly
 * beyond the end of the curve widens it. More than 0.1 V beyond, or outside
 * the temperature limit, gives SBMS_OUT_OF_MODEL and nothing is started.
 */
sbms_status_t sbms_init_from_rest(sbms_t *e, const sbms_model_t *model,
                                  const sbms_config_t *cfg, float voltage_v,
                                  float temp_c, float capacity_ah);

/*
 * One sample. current_a and voltage_v are averages over the last dt_s
 * seconds. Work per call is fixed apart from the temperature lookup.
 *
 * Call it also when a sensor gives no usable reading, with NAN in its place, so
 * that the time is counted. The band stays honest only if it knows about the gap.
 * dt_s above 3600 is refused. After a longer pause, start again from rest.
 */
sbms_status_t sbms_step(sbms_t *e, float current_a, float voltage_v,
                        float temp_c, float dt_s);

/* Before a successful start the result is "nothing is known": a band of 0 to 1,
 * soc and capacity_ah 0. */
void sbms_get(const sbms_t *e, sbms_estimate_t *out);

const char *sbms_cause_name(sbms_cause_t cause);

/* Model lookups, exposed for tests and tools. */
float sbms_ocv(const sbms_model_t *m, float soc, float temp_c, float *slope);
/* False if the model cannot turn this rest into an SOC: see sbms_init_from_rest. */
bool sbms_rest_usable(const sbms_model_t *m, float voltage_v, float temp_c);
float sbms_soc_from_ocv(const sbms_model_t *m, float voltage_v, float temp_c);

#ifdef __cplusplus
}
#endif
#endif
