static double shiftOdds(double p, double shift) {
  return p / (p + (1 - p) * std::exp(-shift));
}
static double adjustment(const double *b, const double *x) {
  double z = 0;
  for (int i = 0; i < 20; ++i)
    z += b[i] * x[i];
  return z;
}
static double fourthChoice(const double *b, int h, int t, int f, int y, int l) {
  double q = h * 300. / (t + 100), trail = l < 0;
  double x[] = {1.,
                double(y == 1),
                double(y == 2),
                double(y >= 7),
                double(f > 60),
                double(f <= 40),
                double(h),
                double(h * (y >= 7)),
                q,
                q * trail,
                q * (l > 0),
                q * (l <= -9),
                trail,
                trail * (y >= 7),
                min(y, 12) / 10.,
                h * trail,
                double(l >= 9),
                double(h * (l <= -9)),
                q * trail * (y >= 7),
                q * trail * (y == 1)};
  return adjustment(b, x);
}
static void strategy(const double *b, int d, int h, int t, int f, int y, int l,
                     double &run, double &scr, double &pick) {
  double lead = clip(l / 14., -1.5, 1.5);
  double x[] = {1.,
                double(d == 1),
                double(d == 2),
                double(d == 3),
                double(y == 1),
                double(y >= 7),
                lead,
                double(h),
                h * lead,
                double(f <= 20),
                double(f > 60),
                double(f <= 4),
                h * 600. / (t + 300) * lead,
                double(h * (d == 1)),
                double(h * (d == 2)),
                double(d == 4 && y == 1),
                double(y == 10),
                double(d == 4),
                300. / (t + 100),
                h * 300. / (t + 100)};
  run = shiftOdds(run, adjustment(b, x));
  double w = clip((t - 120.) / 90, 0, 1);
  scr = shiftOdds(scr, w * adjustment(b + 20, x));
  pick = w * adjustment(b + 40, x);
}
