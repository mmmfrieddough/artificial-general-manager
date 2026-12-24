// Shift the existing depth distribution within the physically reachable
// part of each depth band. The end zone has a separate weight.
struct Hurry {
  double x[16], w;
  const double *coef;
  Hurry(const double *b, int t, int h, int lead, int f, int o) : coef(b) {
    double last = h == 1, close = logistic((40. - f) / 6),
           quick = 12. / (12 + t), chase = last * (lead < 0);
    double vals[] = {1.,
                     last,
                     chase,
                     last * (lead <= -4),
                     double(o == 0),
                     quick * 2,
                     quick * (o == 0) * 2,
                     quick * close * 2,
                     quick * chase * 2,
                     close,
                     std::exp(-f / 12.),
                     min(t / 90., 1.)};
    std::copy(vals, vals + 12, x);
    w = clip((120. - t) / 30, 0, 1);
  }
  int depth(const double *cdf, int f, double u, const double *shift) {
    int end[] = {min(2, f - 1) + 15, min(9, f - 1) + 15, min(19, f - 1) + 15,
                 min(65, f - 1) + 15, 80};
    double mass[5], sum = 0, prev = 0;
    for (int j = 0; j < 5; ++j) {
      double dot = 0;
      for (int k = 0; k < 12; ++k)
        dot += x[k] * coef[k * 5 + j];
      mass[j] = (cdf[end[j]] - prev) * std::exp(w * dot + shift[j]);
      sum += mass[j];
      prev = cdf[end[j]];
    }
    u *= sum;
    for (int j = 0; j < 5; ++j) {
      if (u < mass[j]) {
        int start = j == 0 ? 0 : end[j - 1] + 1;
        double low = start == 0 ? 0 : cdf[start - 1];
        double val = low + (cdf[end[j]] - low) * (u / mass[j]);
        return min(
            end[j],
            int(std::upper_bound(cdf + start, cdf + end[j] + 1, val) - cdf));
      }
      u -= mass[j];
    }
    return int(std::lower_bound(cdf, cdf + 81, 1.) - cdf);
  }
  double adjust(double p, int a, int f, int offset) {
    x[12] = a / 20.;
    x[13] = a >= f;
    x[14] = a <= 2;
    x[15] = a >= 20;
    double v = 0;
    for (int j = 0; j < 16; ++j)
      v += x[j] * coef[offset + j];
    return p / (p + (1 - p) * std::exp(-v * w));
  }
};
static double kickNow(const double *weights, int t, int h, int l, int f,
                      int o) {
  double v[] = {1.,
                (7. - t) / 3,
                max(0, t - 10) / 3.,
                max(0, t - 20) / 5.,
                (f - 36.) / 10,
                max(0, f - 41) / 3.,
                max(0, f - 48) / 3.,
                double(o == 0),
                double(h == 1 && l == -3),
                double(h == 1 && l >= -2),
                double(h == 1 && l == 0),
                double(h == 1 && l >= -2 && o == 0)};
  double sum = 0;
  for (int i = 0; i < 12; ++i)
    sum += v[i] * weights[i];
  return logistic(sum);
}
static double stopChance(const Pace &c, const double *b, int j, int t, int k,
                         int g, int o, int down, int need, int l, int f) {
  double e = std::exp(-t / 15.), gain = clip(g, 0, 35);
  double v[] = {1.,
                double(k == 1),
                double(k == 5),
                gain / 20,
                double(o == 0),
                double(down == 1),
                double(g >= need),
                double(l >= -3),
                double(f - gain <= 36),
                t / 60.,
                e,
                e * (o == 0),
                double(t <= 20),
                double(t <= 12)};
  int row = j == 1 ? 0 : j == 2 ? 1 : 2;
  double delta = 0;
  for (int i = 0; i < 14; ++i)
    delta += b[row * 14 + i] * v[i];
  return logistic(c.mean(j) + clip((80. - t) / 20, 0, 1) * delta);
}
static void runChoice(const double *b, int t, int f, int d, int l, int o, int y,
                      double &runLogit, double &scramble) {
  bool protect = f <= 40 && l >= -3;
  double q = 20. / (10 + t), w = clip((120. - t) / 40, 0, 1);
  double x[] = {1.,
                t / 90.,
                q,
                double(protect),
                double(protect && o > 0),
                double(protect && l == -3),
                double(o == 0),
                double(f <= 40),
                double(f <= 4),
                double(y <= 2),
                (o == 0) * q,
                double(t <= 25 && o == 0),
                double(d >= 3),
                double(d == 4),
                f / 70.,
                double(protect && o > 0 && t <= 25)};
  double logit = -3;
  for (int j = 0; j < 16; ++j) {
    runLogit += w * b[j] * x[j];
    logit += b[j + 16] * x[j];
  }
  scramble += w * (logistic(logit) - scramble);
}
