// Kicks, and how far whoever takes the ball on one or on a turnover runs it back.
enum {
  ON_KICKOFF,
  ON_PUNT = ON_KICKOFF + 3,
  ON_PICK = ON_PUNT + 3,
  ON_FUMBLE = ON_PICK + 4,
  ON_SACK,
  RUNBACKS
};
enum { KICKOFF_TIME, PUNT_TIME, DEAD_PUNT_TIME, PICK_TIME, FUMBLE_TIME, TIMES };

// Matches the order packed() in runbacks.py writes, all doubles.
struct Runbacks {
  static constexpr int REACH = 111, TENTHS = 11;
  static double tenth(const double *a, double u) {
    int i = min(TENTHS - 2, int(u * (TENTHS - 1)));
    return a[i] + (u * (TENTHS - 1) - i) * (a[i + 1] - a[i]);
  }
  struct Punt {
    // Where the ball comes down: its yard line for a punt from the kicking
    // side's own 40 or beyond, and the yards kicked from farther back.
    double touchback, returned, dead[TENTHS], caught[TENTHS];
    int landing(int f, bool back, double u) const {
      int x = int(std::round(tenth(back ? caught : dead, u)));
      return max(1, f > 60 ? f - x : x);
    }
  };
  // The chance of getting at least each number of yards.
  double reach[RUNBACKS][REACH];
  double kickoffReturned, kickoffLost, puntLost, puntBlocked, blockedPuntScored,
      blockedPuntLoss[2], fieldGoalBlocked[3], blockedKickScored, extraPointBlocked,
      blockedTryReturned, failedTwoReturned, keptFumbleScored;
  double caught[TENTHS];
  Punt punts[9];
  double seconds[TIMES][3];

  // All `togo` yards, at most 110, are a touchdown.
  int yards(int kind, int togo, double u) const {
    const double *a = reach[kind];
    int n = 0;
    while (n < togo && u < a[n + 1])
      ++n;
    return n;
  }
  const Punt &punt(int f) const {
    return punts[(f > 40) + (f > 45) + (f > 50) + (f > 55) + (f > 60) +
                 (f > 65) + (f > 70) + (f > 80)];
  }
  int lasting(int time, double yards, double noise) const {
    const double *a = seconds[time];
    return max(1, int(std::round(a[0] + a[1] * yards + a[2] * noise)));
  }
};
