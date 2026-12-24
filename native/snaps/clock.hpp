// Features of the snap and its result. Only the first row (run choice) is
// evaluated without an outcome. The remaining rows predict the next snap.
struct Pace {
  double x[64];
  const double *w;
  Pace(const double *weights, int t, int half, int l, int f, int d, int y,
       int o, int b, int k, int g)
      : w(weights) {
    double last = half != 0, win = last && l > 0, trail = last && l < 0;
    double need = last && l <= -4 && l >= -8, tied = last && l == 0,
           kick = last && l >= -3 && l <= 0;
    double near = y <= 2, change = g >= y, fourth = !change && d == 3,
           spot = f - g;
    double range = logistic((40 - spot) / 5), deep = logistic((spot - 60) / 6);
    double s = 60. / (60 + t), rush = min(1., 30. / (5 + t)),
           few = logistic((42. - t) / 7);
    double late = min(t, 150) / 120., final = t <= 120,
           lead = clip(l / 12., -1.5, 1.5) * last;
    double a[] = {1.,
                  double(d == 1),
                  double(d == 2),
                  double(d == 3),
                  double(d == 4),
                  near,
                  min(y, 20) / 10.,
                  double(k == 1),
                  double(k == 4),
                  double(k == 5),
                  clip(g, -10, 30) / 15,
                  change,
                  fourth,
                  spot / 60,
                  range,
                  deep,
                  std::exp(-spot / 9),
                  max(spot - 75, 0.) / 10,
                  s,
                  rush,
                  few,
                  late,
                  final,
                  60. / (t + 6),
                  o / 3.,
                  b / 3.,
                  double(o == 0),
                  double(b == 0),
                  double(o == 1),
                  double(b == 1),
                  win,
                  trail,
                  need,
                  tied,
                  kick,
                  lead,
                  double(last && std::abs(l) > 8),
                  double(last && std::abs(l) > 16),
                  double(last && l == -3),
                  range * few,
                  range * late,
                  deep * few,
                  deep * late,
                  range * kick,
                  range * need,
                  fourth * range,
                  fourth * win,
                  trail * late,
                  win * late,
                  trail * few,
                  win * few,
                  (o == 0) * few,
                  (b == 0) * few,
                  change * few,
                  (k == 1) * few,
                  (k == 1) * late,
                  deep * trail,
                  lead * range,
                  fourth * few,
                  double(y <= 1),
                  near * late,
                  change * late,
                  trail * final,
                  win * final};
    static_assert(sizeof(a) == sizeof(x));
    std::copy(a, a + 64, x);
  }
  double mean(int j) const {
    double sum = 0;
    for (int i = 0; i < 64; i++)
      sum += x[i] * w[64 * j + i];
    return sum;
  }
  double prob(int j) const { return logistic(mean(j)); }
};
