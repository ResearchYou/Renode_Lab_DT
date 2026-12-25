/* The loops of trusted/tools/replay.py, operation by operation, so that the doubles are the same. */
#define STA 50
#define LTA 1000

void biquad(const double *c, const double *in, double *out, int n)
{
    double z1 = 0.0, z2 = 0.0;

    for (int i = 0; i < n; i++) {
        double x = in[i], y = c[0] * x + z1;

        z1 = c[1] * x - c[3] * y + z2;
        z2 = c[2] * x - c[4] * y;
        out[i] = y;
    }
}

void ratios(const double *y, double *out, int n)
{
    double sta[STA] = {0}, lta[LTA] = {0}, s = 0.0, l = 0.0;

    for (int k = 0; k < n; k++) {
        double e = y[k] * y[k];

        s += e - sta[k % STA];
        sta[k % STA] = e;
        l += e - lta[k % LTA];
        lta[k % LTA] = e;
        out[k] = k + 1 < LTA || l <= 1e-4 * LTA ? 0.0 : (s / STA) / (l / LTA);
    }
}

/* The first sample of the first run of `confirm` ratios at or above 4.0, or -1; *longest is the longest run
 * among the first `before` samples. */
int first_run(const double *r, int n, int confirm, int before, int *longest)
{
    int run = 0, found = -1;

    *longest = 0;
    for (int i = 0; i < n; i++) {
        run = r[i] >= 4.0 ? run + 1 : 0;
        if (run == confirm && found < 0) {
            found = i - confirm + 1;
        }
        if (i < before && run > *longest) {
            *longest = run;
        }
    }
    return found;
}
