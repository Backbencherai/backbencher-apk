/* The two loops of engines/egarchx.py, compiled ahead of time because Numba and LLVM weigh 200 MB. */
#include <math.h>
#include <stdlib.h>

static double limit(double v) { return v > 20.0 ? 20.0 : v < -20.0 ? -20.0 : v; }

void eg_filter(const double *p, const double *r, const double *x, long n, long k, double lv0, double eabs, double *lv) {
    lv[0] = lv0;
    for (long t = 0; t < n; t++) {
        double z = (r[t] - p[0]) * exp(-0.5 * lv[t]);
        double v = p[1] + p[4] * lv[t] + p[2] * (fabs(z) - eabs) + p[3] * z;
        for (long j = 0; j < k; j++) v += p[5 + j] * x[t * k + j];
        lv[t + 1] = limit(v);
    }
}

void eg_simulate(const double *p, double lv1, const double *xT, const double *rho, long k, double eabs, const double *z, long n, long h, double *mean) {
    for (long s = 0; s < h; s++) mean[s] = 0.0;
    for (long i = 0; i < n; i++) {
        double lv = lv1;
        for (long s = 0; s < h; s++) {
            double e = z[i * h + s];
            mean[s] += exp(lv);
            double v = p[1] + p[4] * lv + p[2] * (fabs(e) - eabs) + p[3] * e;
            for (long j = 0; j < k; j++) v += p[5 + j] * xT[j] * pow(rho[j], (double)(s + 1));
            lv = limit(v);
        }
    }
    for (long s = 0; s < h; s++) mean[s] /= n;
}
