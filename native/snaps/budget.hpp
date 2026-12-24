// Before the warning a clock-saving timeout and an ordinary timeout
// have different effects on time to the next snap.
struct Budget {
  double x[42];
  const double *coef;
  Budget(const double *b0, int l, int t, int d, int y, int f, int o, int b,
         int k, int g)
      : coef(b0) {
    double late = logistic((290. - t) / 32), near = logistic((38. - f) / 6);
    double v[] = {1.,
                  double(t <= 900),
                  double(t <= 450),
                  late,
                  logistic((200. - t) / 20),
                  logistic((141. - t) / 6),
                  double(t <= 150),
                  double(t <= 120),
                  double(l > 0),
                  double(l == 0),
                  double(l > 8),
                  double(l > 16),
                  double(l > 23),
                  double(l < 0),
                  double(l < -8),
                  double(l < -16),
                  late * (l > 0),
                  late * (l == 0),
                  late * (l > 8),
                  late * (l > 16),
                  late * (l < 0),
                  o / 3.,
                  b / 3.,
                  double(o == 1),
                  double(b == 1),
                  near,
                  double(d == 1),
                  double(d == 2),
                  double(d == 3),
                  double(y <= 2),
                  double(k == 0),
                  double(k == 1),
                  double(k == 4),
                  double(g >= y),
                  double(g < y && d == 3),
                  double(t <= 300 && l > 0),
                  double(t <= 300 && l > 8),
                  double(t <= 300 && l > 16),
                  min(t, 120) / 60.,
                  double(t <= 40),
                  double(f >= 60),
                  min(y, 15) / 10.};
    static_assert(sizeof(v) == sizeof(x));
    std::copy(v, v + 42, x);
  }
  double chance(int j) const {
    double b = j == 0 ? -4 : j == 1 ? -5 : 0;
    for (int i = 0; i < 42; ++i)
      b += x[i] * coef[42 * j + i];
    return logistic(b);
  }
};
static double largeMargin(const double *table, int row, int t, int f, int d,
                          int y, int l) {
  double far = logistic((f - 37.) / 6), early = min(t, 60) / 60.;
  double x[] = {1.,
                t / 120.,
                early,
                far,
                f / 60.,
                std::exp(-f / 10.),
                double(d == 1),
                double(d == 2),
                double(d == 3),
                double(y <= 2),
                min(y, 15) / 10.,
                double(l > 0),
                far * early,
                (l > 0) * early,
                (l > 0) * far,
                min(std::abs(l) - 17, 21) / 10.,
                double(t <= 40),
                double(t <= 12)};
  double odds = 0;
  for (int j = 0; j < 18; ++j)
    odds += x[j] * table[18 * row + j];
  return logistic(odds);
}
