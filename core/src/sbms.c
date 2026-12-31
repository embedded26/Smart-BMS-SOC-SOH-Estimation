#include "sbms.h"

#include <math.h>
#include <stddef.h>
#include <string.h>

#define NX SBMS_NX

/* Physically impossible readings. They indicate a broken sensor or bus. */
#define V_MIN 0.5f
#define V_MAX 6.0f
#define I_ABS_MAX 1000.0f
#define T_MIN (-60.0f)
#define T_MAX 120.0f
#define DT_MAX 3600.0f

/* State limits. They only matter after a gross fault. */
#define Z_MIN (-0.05f)
#define Z_MAX 1.05f
#define RHO_ABS_MAX 2.0f
#define KAPPA_MIN 0.7f
#define KAPPA_MAX 4.0f

#define SLOPE_MIN 0.02f    /* V per unit SOC, for inverting the OCV curve */
#define NIS_SAMPLES 64.0f
#define NIS_LIMIT 9.0f     /* mean squared surprise that ends trust */
#define REST_EXCESS_MAX 0.1f    /* V beyond the ends of the OCV curve */
#define OCV_EXCESS_MAX 0.5f     /* V, the same under load, where the voltage
                                 * drop is uncertain as well */

static float clampf(float x, float lo, float hi)
{
    return x < lo ? lo : (x > hi ? hi : x);
}

/* ---- Table lookup ------------------------------------------------------ */

typedef struct {
    int32_t row;
    float w; /* weight of row + 1 */
} temp_pos_t;

static temp_pos_t locate_temp(const sbms_model_t *m, float temp_c)
{
    temp_pos_t p = {0, 0.0f};
    if (m->n_temp < 2) {
        return p;
    }
    while (p.row < m->n_temp - 2 && temp_c > m->temp_c[p.row + 1]) {
        p.row++;
    }
    const float t0 = m->temp_c[p.row];
    p.w = clampf((temp_c - t0) / (m->temp_c[p.row + 1] - t0), 0.0f, 1.0f);
    return p;
}

/* Factor on the voltage-model error for a temperature beyond the table, or 0
 * if it is too far away for the model to say anything. */
static float temp_widening(const sbms_model_t *m, float temp_c)
{
    const float out = fmaxf(m->temp_c[0] - temp_c,
                            temp_c - m->temp_c[m->n_temp - 1]);
    if (out <= SBMS_TEMP_MARGIN) {
        return 1.0f;
    }
    return out <= SBMS_TEMP_LIMIT ? out / SBMS_TEMP_MARGIN : 0.0f;
}

static float beyond_curve(const sbms_model_t *m, float voltage_v, float temp_c)
{
    return fmaxf(fmaxf(sbms_ocv(m, 0.0f, temp_c, NULL) - voltage_v,
                       voltage_v - sbms_ocv(m, 1.0f, temp_c, NULL)),
                 0.0f);
}

bool sbms_rest_usable(const sbms_model_t *m, float voltage_v, float temp_c)
{
    return voltage_v > V_MIN && voltage_v < V_MAX && temp_c > T_MIN &&
           temp_c < T_MAX && temp_widening(m, temp_c) > 0.0f &&
           beyond_curve(m, voltage_v, temp_c) <= REST_EXCESS_MAX;
}

static float by_temp(const sbms_model_t *m, const float *v, temp_pos_t p)
{
    return m->n_temp < 2 ? v[0] : v[p.row] + p.w * (v[p.row + 1] - v[p.row]);
}

/* Bilinear lookup. Outside 0..1 the end segment is extended if asked. */
static float by_temp_soc(const sbms_model_t *m, const float *table, int32_t n,
                         temp_pos_t p, float soc, bool extend, float *slope)
{
    const float pos = clampf(soc, 0.0f, 1.0f) * (float)(n - 1);
    int32_t k = (int32_t)pos;
    if (k > n - 2) {
        k = n - 2;
    }
    const float *a = table + (size_t)p.row * (size_t)n + k;
    float lo = a[0];
    float hi = a[1];
    if (m->n_temp > 1) {
        const float *b = a + n;
        lo += p.w * (b[0] - lo);
        hi += p.w * (b[1] - hi);
    }
    if (slope != NULL) {
        *slope = (hi - lo) * (float)(n - 1);
    }
    const float frac = (extend ? soc * (float)(n - 1) : pos) - (float)k;
    return lo + frac * (hi - lo);
}

float sbms_ocv(const sbms_model_t *m, float soc, float temp_c, float *slope)
{
    return by_temp_soc(m, m->ocv_v, m->n_ocv, locate_temp(m, temp_c), soc,
                       true, slope);
}

float sbms_soc_from_ocv(const sbms_model_t *m, float voltage_v, float temp_c)
{
    float lo = 0.0f;
    float hi = 1.0f;
    for (int i = 0; i < 20; i++) { /* 2^-20: below single-precision noise */
        const float mid = 0.5f * (lo + hi);
        if (sbms_ocv(m, mid, temp_c, NULL) < voltage_v) {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    return 0.5f * (lo + hi);
}

/* ---- Small fixed-size algebra ------------------------------------------ */

/*
 * The transition matrix differs from identity in five places only:
 *   F[z][kappa] = dz      F[v1][v1] = a1    F[v1][rho] = d1
 *   F[v2][v2]   = a2      F[v2][rho] = d2
 */
typedef struct {
    float dz, a1, d1, a2, d2;
} transition_t;

static void apply_f(const transition_t *f, float v[NX])
{
    v[SBMS_Z] += f->dz * v[SBMS_KAPPA];
    v[SBMS_V1] = f->a1 * v[SBMS_V1] + f->d1 * v[SBMS_RHO];
    v[SBMS_V2] = f->a2 * v[SBMS_V2] + f->d2 * v[SBMS_RHO];
}

static void transpose(float p[NX][NX])
{
    for (int i = 0; i < NX; i++) {
        for (int j = i + 1; j < NX; j++) {
            const float t = p[i][j];
            p[i][j] = p[j][i];
            p[j][i] = t;
        }
    }
}

/* P <- F P F'. Rows of P are F-transformed twice, with a transpose between. */
static void congruence_f(const transition_t *f, float p[NX][NX])
{
    for (int pass = 0; pass < 2; pass++) {
        for (int i = 0; i < NX; i++) {
            apply_f(f, p[i]);
        }
        transpose(p);
    }
}

/* The measurement row is [slope, 1, 1, h_rho, 0]. */
typedef struct {
    float z, rho;
} meas_row_t;

static float dot_h(const meas_row_t *h, const float v[NX])
{
    return h->z * v[SBMS_Z] + v[SBMS_V1] + v[SBMS_V2] + h->rho * v[SBMS_RHO];
}

/* v <- (I - K H) v */
static void apply_ikh(const meas_row_t *h, const float k[NX], float v[NX])
{
    const float hv = dot_h(h, v);
    for (int i = 0; i < NX; i++) {
        v[i] -= k[i] * hv;
    }
}

static void congruence_ikh(const meas_row_t *h, const float k[NX],
                           float p[NX][NX])
{
    for (int pass = 0; pass < 2; pass++) {
        for (int i = 0; i < NX; i++) {
            apply_ikh(h, k, p[i]);
        }
        transpose(p);
    }
}

static void symmetrise(float p[NX][NX])
{
    for (int i = 0; i < NX; i++) {
        for (int j = i + 1; j < NX; j++) {
            const float a = 0.5f * (p[i][j] + p[j][i]);
            p[i][j] = a;
            p[j][i] = a;
        }
        if (p[i][i] < 0.0f) {
            p[i][i] = 0.0f;
        }
    }
}

/* ---- Set-up ------------------------------------------------------------ */

void sbms_default_config(sbms_config_t *cfg)
{
    if (cfg == NULL) {
        return;
    }
    cfg->sigma_capacity = 0.05f;
    cfg->sigma_current_offset = 0.010f;
    cfg->sigma_current_gain = 0.003f;
    cfg->sigma_voltage_offset = 0.002f;
    cfg->sigma_voltage_noise = 0.100f;
    cfg->sigma_rho = 0.2f;
    cfg->walk_rho = 0.2f;
    cfg->walk_kappa = 0.0f;
    cfg->polarisation_error = 0.05f;
    cfg->prior_current_a = 0.0f;
    cfg->load_error = 0.4f;
    cfg->model_error_length = 0.05f;
    cfg->missing_current_c = 1.0f;
    cfg->outlier_sigma = 5.0f;
    cfg->soc_band = 2.0f;
    cfg->capacity_band = 2.0f;
}

static bool non_negative(float v)
{
    return isfinite(v) && v >= 0.0f;
}

static bool config_valid(const sbms_config_t *c)
{
    return non_negative(c->sigma_capacity) &&
           non_negative(c->sigma_current_offset) &&
           non_negative(c->sigma_current_gain) &&
           non_negative(c->sigma_voltage_offset) &&
           non_negative(c->sigma_voltage_noise) &&
           c->sigma_voltage_noise > 0.0f && non_negative(c->sigma_rho) &&
           non_negative(c->walk_rho) && non_negative(c->walk_kappa) &&
           non_negative(c->polarisation_error) &&
           non_negative(c->prior_current_a) && non_negative(c->load_error) &&
           non_negative(c->model_error_length) &&
           c->model_error_length > 0.0f &&
           non_negative(c->missing_current_c) &&
           non_negative(c->outlier_sigma) &&
           non_negative(c->soc_band) &&
           non_negative(c->capacity_band);
}

static bool model_valid(const sbms_model_t *m)
{
    if (!(isfinite(m->q_nominal_ah) && m->q_nominal_ah > 0.0f) ||
        m->n_temp < 1 || m->n_ocv < 2 || m->n_par < 2 || !m->temp_c ||
        !m->ocv_v || !m->r0_ohm || !m->r1_ohm || !m->r2_ohm || !m->sigma_v ||
        !m->tau1_s || !m->tau2_s || !m->i0_a) {
        return false;
    }
    for (int32_t t = 0; t < m->n_temp; t++) {
        if ((t > 0 && !(m->temp_c[t] > m->temp_c[t - 1])) ||
            !(m->tau1_s[t] > 0.0f) || !(m->tau2_s[t] > 0.0f) ||
            !(m->i0_a[t] > 0.0f)) {
            return false;
        }
    }
    return true;
}

sbms_status_t sbms_init(sbms_t *e, const sbms_model_t *model,
                        const sbms_config_t *cfg, float soc, float soc_sigma,
                        float capacity_ah)
{
    if (e == NULL || model == NULL || cfg == NULL || !config_valid(cfg) ||
        !model_valid(model) || !isfinite(soc) || !non_negative(soc_sigma) ||
        !isfinite(capacity_ah)) {
        return SBMS_BAD_ARGUMENT;
    }
    const sbms_config_t copy = *cfg; /* cfg may be &e->cfg, on a restart */
    memset(e, 0, sizeof *e);
    e->model = model;
    e->cfg = copy;
    e->temp_c = model->temp_c[model->n_temp / 2]; /* until one is measured */
    e->x[SBMS_Z] = clampf(soc, 0.0f, 1.0f);
    e->x[SBMS_KAPPA] =
        capacity_ah > 0.0f
            ? clampf(model->q_nominal_ah / capacity_ah, KAPPA_MIN, KAPPA_MAX)
            : 1.0f;
    e->s[SBMS_CAUSE_INITIAL_SOC][SBMS_Z] = soc_sigma;
    e->s[SBMS_CAUSE_CAPACITY][SBMS_KAPPA] =
        e->x[SBMS_KAPPA] * cfg->sigma_capacity;
    e->n_cov[SBMS_RHO][SBMS_RHO] = cfg->sigma_rho * cfg->sigma_rho;
    return SBMS_OK;
}

static float model_sigma(const sbms_t *e, temp_pos_t tp, float soc)
{
    const float s = by_temp_soc(e->model, e->model->sigma_v, e->model->n_par,
                                tp, soc, false, NULL);
    const float o = e->cfg.sigma_voltage_offset;
    return sqrtf(s * s + o * o);
}

sbms_status_t sbms_init_from_rest(sbms_t *e, const sbms_model_t *model,
                                  const sbms_config_t *cfg, float voltage_v,
                                  float temp_c, float capacity_ah)
{
    if (!(voltage_v > V_MIN && voltage_v < V_MAX) ||
        !(temp_c > T_MIN && temp_c < T_MAX)) {
        return SBMS_BAD_ARGUMENT;
    }
    const sbms_status_t st =
        sbms_init(e, model, cfg, 0.5f, 0.0f, capacity_ah);
    if (st != SBMS_OK) {
        return st;
    }
    const float widen = temp_widening(model, temp_c);
    const float excess = beyond_curve(model, voltage_v, temp_c);
    if (!sbms_rest_usable(model, voltage_v, temp_c)) {
        memset(e, 0, sizeof *e); /* every later call then does nothing */
        return SBMS_OUT_OF_MODEL;
    }
    const float soc = sbms_soc_from_ocv(model, voltage_v, temp_c);
    float slope = 0.0f;
    (void)sbms_ocv(model, soc, temp_c, &slope);
    if (slope < SLOPE_MIN) {
        slope = SLOPE_MIN;
    }
    const float sigma_b =
        widen * model_sigma(e, locate_temp(model, temp_c), soc) + excess;
    e->x[SBMS_Z] = soc;
    e->temp_c = temp_c;

    /* This SOC is wrong *because of* the voltage-model error, so it is booked
     * under that cause and correlated with it. The filter therefore knows that
     * further readings at the same SOC repeat the same evidence. Fast
     * mismatch is absent at rest, so sigma_voltage_noise is not added. */
    e->b_cross[SBMS_Z] = sigma_b / slope;
    e->b_cov[SBMS_Z][SBMS_Z] = e->b_cross[SBMS_Z] * e->b_cross[SBMS_Z];
    return SBMS_OK;
}

/* ---- Filter ------------------------------------------------------------ */

/* An unusable current is passed as 0 with `measured` false. */
static void predict(sbms_t *e, float i_a, bool measured, temp_pos_t tp,
                    float dt_s)
{
    const sbms_model_t *m = e->model;
    const sbms_config_t *c = &e->cfg;
    float *x = e->x;

    const float full = dt_s / (3600.0f * m->q_nominal_ah);
    const float z = x[SBMS_Z];
    const float scale = expf(x[SBMS_RHO]);
    const float i0 = by_temp(m, m->i0_a, tp);
    const float r1 =
        by_temp_soc(m, m->r1_ohm, m->n_par, tp, z, false, NULL);
    const float r2 =
        by_temp_soc(m, m->r2_ohm, m->n_par, tp, z, false, NULL);

    if (e->started == 0u) {
        /* Switched on under load: the polarisation is there but unknown. */
        const float v1 = r1 * c->prior_current_a;
        const float v2 = r2 * c->prior_current_a;
        e->n_cov[SBMS_V1][SBMS_V1] += v1 * v1;
        e->n_cov[SBMS_V2][SBMS_V2] += v2 * v2;
        e->started = 1u;
    }

    transition_t f;
    f.a1 = expf(-dt_s / by_temp(m, m->tau1_s, tp));
    f.a2 = expf(-dt_s / by_temp(m, m->tau2_s, tp));
    const float drive1 = scale * r1 * i0 * asinhf(i_a / i0);
    const float drive2 = scale * r2 * i_a;
    f.d1 = (1.0f - f.a1) * drive1;
    f.d2 = (1.0f - f.a2) * drive2;
    f.dz = i_a * full;

    /* At 10 mA and 10 Hz one SOC increment is about the size of a float's
     * last digit, so plain addition would lose it. Kahan summation keeps it. */
    const float step = x[SBMS_KAPPA] * f.dz;
    const float add = step - e->z_carry;
    const float sum = z + add;
    e->z_carry = (sum - z) - add;
    x[SBMS_Z] = sum;
    x[SBMS_V1] = f.a1 * x[SBMS_V1] + f.d1;
    x[SBMS_V2] = f.a2 * x[SBMS_V2] + f.d2;

    for (int j = 0; j < SBMS_CONST_CAUSES; j++) {
        apply_f(&f, e->s[j]);
    }
    e->s[SBMS_CAUSE_CURRENT_OFFSET][SBMS_Z] +=
        x[SBMS_KAPPA] * full * c->sigma_current_offset;
    e->s[SBMS_CAUSE_CURRENT_GAIN][SBMS_Z] += step * c->sigma_current_gain;
    if (!measured) {
        /* An unmeasured current is an offset of unknown size. It moves the
         * polarisation too, which tells the filter afterwards how to read the
         * voltage. Several gaps add up as if they had the same current. */
        float *lost = e->s[SBMS_CAUSE_CURRENT_OFFSET];
        const float i = c->missing_current_c * m->q_nominal_ah;
        lost[SBMS_Z] += x[SBMS_KAPPA] * full * i;
        lost[SBMS_V1] += (1.0f - f.a1) * scale * r1 * i0 * asinhf(i / i0);
        lost[SBMS_V2] += (1.0f - f.a2) * scale * r2 * i;
    }

    /* The voltage-model error changes with charge moved, not with time. */
    const float phi = expf(-fabsf(step) / c->model_error_length);
    congruence_f(&f, e->b_cov);
    apply_f(&f, e->b_cross);
    for (int i = 0; i < NX; i++) {
        e->b_cross[i] *= phi;
    }

    congruence_f(&f, e->n_cov);
    const float hours = dt_s / 3600.0f;
    const float q1 = c->polarisation_error * drive1;
    const float q2 = c->polarisation_error * drive2;
    e->n_cov[SBMS_V1][SBMS_V1] += (1.0f - f.a1 * f.a1) * q1 * q1;
    e->n_cov[SBMS_V2][SBMS_V2] += (1.0f - f.a2 * f.a2) * q2 * q2;
    e->n_cov[SBMS_RHO][SBMS_RHO] += c->walk_rho * c->walk_rho * hours;
    e->n_cov[SBMS_KAPPA][SBMS_KAPPA] += c->walk_kappa * c->walk_kappa * hours;
}

/* The measurement update proper, for gain pht / s. */
static void absorb(sbms_t *e, const meas_row_t *h, const float pht[NX],
                   float s, float r, float sigma_b, float innovation)
{
    float *x = e->x;
    float k[NX];
    for (int i = 0; i < NX; i++) {
        k[i] = pht[i] / s;
        x[i] += k[i] * innovation;
    }
    e->z_carry = 0.0f;

    for (int j = 0; j < SBMS_CONST_CAUSES; j++) {
        apply_ikh(h, k, e->s[j]);
    }

    /* e+ = (I-KH) e + K (sigma_b beta + n), split between the two causes. */
    float kb[NX];
    apply_ikh(h, k, e->b_cross);
    for (int i = 0; i < NX; i++) {
        kb[i] = k[i] * sigma_b;
    }
    congruence_ikh(h, k, e->b_cov);
    congruence_ikh(h, k, e->n_cov);
    for (int i = 0; i < NX; i++) {
        for (int j = 0; j < NX; j++) {
            e->b_cov[i][j] += e->b_cross[i] * kb[j] + kb[i] * e->b_cross[j] +
                              kb[i] * kb[j];
            e->n_cov[i][j] += k[i] * k[j] * r;
        }
    }
    for (int i = 0; i < NX; i++) {
        e->b_cross[i] += kb[i];
    }
    symmetrise(e->b_cov);
    symmetrise(e->n_cov);

    x[SBMS_Z] = clampf(x[SBMS_Z], Z_MIN, Z_MAX);
    x[SBMS_RHO] = clampf(x[SBMS_RHO], -RHO_ABS_MAX, RHO_ABS_MAX);
    x[SBMS_KAPPA] = clampf(x[SBMS_KAPPA], KAPPA_MIN, KAPPA_MAX);
}

/* Returns false if the voltage was not used. */
static bool correct(sbms_t *e, float i_a, float v_v, temp_pos_t tp,
                    float widen)
{
    const sbms_model_t *m = e->model;
    const float *x = e->x;
    const float z = x[SBMS_Z];

    meas_row_t h;
    const float ocv =
        by_temp_soc(m, m->ocv_v, m->n_ocv, tp, z, true, &h.z);
    const float drop =
        expf(x[SBMS_RHO]) * i_a *
        by_temp_soc(m, m->r0_ohm, m->n_par, tp, z, false, NULL);
    h.rho = drop;

    const float sigma_b = widen * model_sigma(e, tp, z);
    const float under_load = drop + x[SBMS_V1] + x[SBMS_V2];
    const float innovation = v_v - (ocv + under_load);

    /* No charge state of this cell explains such a voltage: a loose sense wire
     * or a stuck converter, however long it lasts. */
    const float implied = v_v - under_load;
    const float slack = OCV_EXCESS_MAX + fabsf(under_load);
    if (e->cfg.outlier_sigma > 0.0f &&
        (implied < by_temp_soc(m, m->ocv_v, m->n_ocv, tp, 0.0f, true, NULL) -
                       slack ||
         implied > by_temp_soc(m, m->ocv_v, m->n_ocv, tp, 1.0f, true, NULL) +
                       slack)) {
        return false;
    }

    /* Fast mismatch grows with load, so a sample taken at rest counts more. */
    const float load = widen * e->cfg.load_error * under_load;
    const float r =
        e->cfg.sigma_voltage_noise * e->cfg.sigma_voltage_noise + load * load;

    /* pht = P H' - cov(e, sigma_b * beta), with P summed over all causes. */
    float pht[NX];
    for (int i = 0; i < NX; i++) {
        pht[i] = dot_h(&h, e->b_cov[i]) + dot_h(&h, e->n_cov[i]) -
                 sigma_b * e->b_cross[i];
    }
    for (int j = 0; j < SBMS_CONST_CAUSES; j++) {
        const float hs = dot_h(&h, e->s[j]);
        for (int i = 0; i < NX; i++) {
            pht[i] += e->s[j][i] * hs;
        }
    }
    float s = dot_h(&h, pht) - sigma_b * dot_h(&h, e->b_cross) +
              sigma_b * sigma_b + r;
    if (!(s > r)) {
        s = r; /* rounding only; the exact value is never below r */
    }

    /* One sample may neither move the state far nor use up the trust below. At
     * the default settings about 30 outliers in a row do. */
    const float limit = e->cfg.outlier_sigma * e->cfg.outlier_sigma;
    const float surprise = innovation * innovation / s;
    const bool outlier = limit > 0.0f && surprise > limit;
    if (!outlier) {
        absorb(e, &h, pht, s, r, sigma_b, innovation);
    }
    e->nis += ((outlier ? limit : surprise) - e->nis) / NIS_SAMPLES;

    /* A lasting mismatch this large contradicts the claimed uncertainty,
     * typically after a start that was several sigma off. A linear filter
     * would call it model error forever. Admit that the SOC itself may be
     * wrong by as much as the mismatch implies, and let the data decide. */
    if (e->nis > NIS_LIMIT) {
        const float gap = innovation / (h.z > SLOPE_MIN ? h.z : SLOPE_MIN);
        const float open = clampf(fabsf(gap), 0.02f, 0.3f);
        e->n_cov[SBMS_Z][SBMS_Z] += open * open;
        e->nis = 1.0f;
        e->reopened++;
    }
    return !outlier;
}

sbms_status_t sbms_step(sbms_t *e, float current_a, float voltage_v,
                        float temp_c, float dt_s)
{
    if (e == NULL || e->model == NULL) {
        return SBMS_BAD_ARGUMENT;
    }
    /* Comparisons are written so that NaN fails them. */
    if (!(dt_s > 0.0f && dt_s <= DT_MAX)) {
        return SBMS_REJECTED;
    }
    /* Charge flows whether or not the temperature is known. The last one is
     * good enough to count it, but not to read the voltage. */
    const bool temp_ok = temp_c > T_MIN && temp_c < T_MAX;
    if (temp_ok) {
        e->temp_c = temp_c;
    }
    const temp_pos_t tp = locate_temp(e->model, e->temp_c);
    if (!(fabsf(current_a) <= I_ABS_MAX)) {
        predict(e, 0.0f, false, tp, dt_s);
        e->coasted++;
        return SBMS_REJECTED;
    }
    predict(e, current_a, true, tp, dt_s);
    const float widen = temp_ok ? temp_widening(e->model, temp_c) : 0.0f;
    if (!(voltage_v > V_MIN && voltage_v < V_MAX) || !(widen > 0.0f) ||
        !correct(e, current_a, voltage_v, tp, widen)) {
        e->coasted++;
        return SBMS_COASTED;
    }
    e->coasted = 0;
    return SBMS_OK;
}

void sbms_get(const sbms_t *e, sbms_estimate_t *out)
{
    if (out == NULL) {
        return;
    }
    if (e == NULL || e->model == NULL) {
        /* Nothing was started. Say that nothing is known, rather than leave
         * whatever the caller had in there. */
        memset(out, 0, sizeof *out);
        out->soc_sigma = 1.0f;
        out->soc_high = 1.0f;
        out->share[SBMS_CAUSE_INITIAL_SOC] = 1.0f;
        out->dominant = SBMS_CAUSE_INITIAL_SOC;
        return;
    }
    float part[SBMS_CAUSE_COUNT];
    float var_kappa = e->b_cov[SBMS_KAPPA][SBMS_KAPPA] +
                      e->n_cov[SBMS_KAPPA][SBMS_KAPPA];
    for (int j = 0; j < SBMS_CONST_CAUSES; j++) {
        part[j] = e->s[j][SBMS_Z] * e->s[j][SBMS_Z];
        var_kappa += e->s[j][SBMS_KAPPA] * e->s[j][SBMS_KAPPA];
    }
    part[SBMS_CAUSE_VOLTAGE_MODEL] = e->b_cov[SBMS_Z][SBMS_Z];
    part[SBMS_CAUSE_NOISE] = e->n_cov[SBMS_Z][SBMS_Z];

    float total = 0.0f;
    for (int j = 0; j < SBMS_CAUSE_COUNT; j++) {
        total += part[j];
    }
    out->dominant = SBMS_CAUSE_NOISE;
    float top = -1.0f;
    for (int j = 0; j < SBMS_CAUSE_COUNT; j++) {
        out->share[j] = total > 0.0f ? part[j] / total : 0.0f;
        if (out->share[j] > top) {
            top = out->share[j];
            out->dominant = (sbms_cause_t)j;
        }
    }

    const float z = clampf(e->x[SBMS_Z], 0.0f, 1.0f);
    out->soc = z;
    out->soc_sigma = sqrtf(total);
    out->soc_low = clampf(z - e->cfg.soc_band * out->soc_sigma, 0.0f, 1.0f);
    out->soc_high = clampf(z + e->cfg.soc_band * out->soc_sigma, 0.0f, 1.0f);

    const float kappa = e->x[SBMS_KAPPA];
    const float q = e->model->q_nominal_ah;
    const float half = e->cfg.capacity_band * sqrtf(var_kappa);
    out->capacity_ah = q / kappa;
    out->capacity_sigma = sqrtf(var_kappa) / kappa;
    out->capacity_low_ah = q / (kappa + half);
    out->capacity_high_ah =
        q / (kappa - half > 0.25f * kappa ? kappa - half : 0.25f * kappa);
    out->resistance_scale = expf(e->x[SBMS_RHO]);
    out->nis = e->nis;
    out->coasted = e->coasted;
    out->reopened = e->reopened;
}

const char *sbms_cause_name(sbms_cause_t cause)
{
    static const char *const names[SBMS_CAUSE_COUNT] = {
        "initial SOC",  "capacity",      "current offset",
        "current gain", "voltage model", "noise"};
    return (unsigned)cause < (unsigned)SBMS_CAUSE_COUNT ? names[cause]
                                                        : "unknown";
}
