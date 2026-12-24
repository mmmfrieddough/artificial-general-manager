struct Finish {
  double kneel, run, defense;
  Finish(const double *b, int f, int t, int d, int y, int o, int a, int l) {
    double spare = (t - 40 * (4 - d - a)) / 40.;
    double reach = logistic((34. - f) / 4);
    double x[] = {1.,
                  (f - 30) / 12.,
                  max(f - 36, 0) / 5.,
                  max(17 - f, 0) / 8.,
                  t / 60.,
                  min(t, 15) / 6.,
                  double(d == 1),
                  double(d == 2),
                  double(d == 3),
                  min(y, 15) / 10.,
                  double(o == 0),
                  double(a == 0),
                  a / 3.,
                  o / 3.,
                  double(l == 0),
                  reach,
                  double(spare <= 0),
                  clip(spare, -2, 3),
                  reach * (o == 0),
                  reach * (t / 60.),
                  max(10 - t, 0) / 2.,
                  double(o == 0 && t <= 20),
                  double(t <= 40),
                  double(t <= 40 && a == 0)};
    double eta[3] = {};
    for (int j = 0; j < 3; ++j)
      for (int i = 0; i < 24; ++i)
        eta[j] += x[i] * b[24 * j + i];
    kneel = logistic(eta[0]);
    run = logistic(eta[1]);
    defense = logistic(eta[2]);
  }
};
