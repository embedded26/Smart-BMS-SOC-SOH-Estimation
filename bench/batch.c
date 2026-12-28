/* Runs a whole recording through the estimator in one call from Python. */
#include "sbms.h"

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
