/* Runs a whole recording through the estimator in one call from Python. */
#include "sbms.h"
#include "sbms_audit.h"

#include <stddef.h>

int32_t sbms_batch(sbms_t *e, int32_t n, const float *i, const float *v,
                   const float *t, const float *dt, sbms_estimate_t *out);

int32_t sbms_batch(sbms_t *e, int32_t n, const float *i, const float *v,
                   const float *t, const float *dt, sbms_estimate_t *out)
{
    int32_t bad = 0;
    for (int32_t k = 0; k < n; k++) {
        if (sbms_step(e, i[k], v[k], t[k], dt[k]) != SBMS_OK) {
            bad++;
        }
        sbms_get(e, &out[k]);
    }
    return bad;
}

size_t sbms_sizeof(void);

size_t sbms_sizeof(void)
{
    return sizeof(sbms_t);
}

size_t sbms_audit_sizeof(void);

size_t sbms_audit_sizeof(void)
{
    return sizeof(sbms_audit_t);
}

/* Replays the estimator's output of one trip into the audit. */
void sbms_audit_batch(sbms_audit_t *a, int32_t n, const float *i,
                      const float *dt, const sbms_estimate_t *est);

void sbms_audit_batch(sbms_audit_t *a, int32_t n, const float *i,
                      const float *dt, const sbms_estimate_t *est)
{
    for (int32_t k = 0; k < n; k++) {
        sbms_audit_count(a, i[k], dt[k]);
        sbms_audit_log(a, est[k].soc, est[k].soc_sigma);
    }
}
