// Simulate from the next snap to the end of a regular season game.
#include <Python.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>
using std::max;
using std::min;
struct RNG {
  uint64_t s;
  double u() {
    s += 0x9e3779b97f4a7c15ULL;
    uint64_t x = s;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
    return ((x ^ (x >> 31)) >> 11) * 0x1p-53;
  }
  double noise() { return (u() + u() + u() + u() - 2) * 1.732; }
};
static double clip(double x, double a, double b) { return max(a, min(b, x)); }
static double logistic(double x) { return 1 / (1 + std::exp(-x)); }
static int zone(int f) {
  return (f > 1) + (f > 3) + (f > 6) + (f > 10) + (f > 20) + (f > 35) +
         (f > 60);
}
static int dist(int y) {
  return (y > 1) + (y > 2) + (y > 4) + (y > 7) + (y > 10);
}
enum {
  RUSH,
  CATCH,
  MISS,
  PICK,
  SACK,
  SCRAMBLE,
  PUNT,
  FG,
  KNEEL,
  SPIKE,
  PENALTY,
  TRY,
  RETURN
};
// Values of Python's Next. A game with nothing left is never simulated.
enum { NEXT_DOWN, NEXT_TRY, NEXT_KICKOFF, NEXT_UNTIMED = 4 };
#include "budget.hpp"
#include "clock.hpp"
#include "close.hpp"
#include "hurry.hpp"
#include "normal.hpp"
#include "runback.hpp"
#include <optional>
// Match the packed strengths in Matchup.raw. Each side has one starter
// mobility shift and five adjustments for its relief passer.
constexpr int MOBILITY = 26, PASS = MOBILITY + 2, BENCH = PASS + 10, WEEK = BENCH + 18;
constexpr int FIELDS = 18;
enum { STARTER, RELIEF, RESTING };
// Doubles in the packed fit before the runbacks.
constexpr size_t FITTED = 144 * 490 + 3200 + 4 * 20 * 99 * 4 * 81 +
                          36 * 21 * 17 * 80 + 704 + 6 * 128 + 274 + 17 + 106 +
                          87 + 168 + 54 + 256 + 7 + 6;

struct Quarterback {
  int wait, exitClock;
  int role = STARTER, lastDrive = -1;

  double bench(const double *fit, double week, double t, double lead) {
    double mag = min(std::abs(lead), 45.), ahead = lead > 0;
    double gap = max(0., (mag - 10) / 10), clock = (900 - t) / 450;
    double late = clip(clock, 0, 2), end = logistic((360 - t) / 85);
    double stretch = logistic((680 - t) / 150);
    double x[] = {1, clock, late, mag / 14, ahead, gap, late * gap,
                  gap * ahead, late * ahead, double(mag >= 17),
                  double(mag >= 25), stretch * gap, end * gap,
                  stretch * gap * ahead, end * gap * ahead,
                  double(week == 18), week / 9};
    double v = fit[17] * clip((1200 - t) / 300, 0, 1) * clip((mag - 8) / 9, 0, 1);
    for (int i = 0; i < 17; ++i)
      v += fit[i] * x[i];
    return logistic(v);
  }

  void before(int half, int t, int drive, int lead, const double *strength, RNG &rng) {
    if (role == RESTING)
      return;
    role = wait > 0 || max(0, t + 1800 * (1 - half)) < exitClock ? RELIEF : STARTER;
    if (drive == lastDrive)
      return;
    lastDrive = drive;
    // Ordinary exits are sampled separately, so only the excess over a
    // one-score game counts as a blowout substitution.
    if (role == STARTER && half == 1 && std::abs(lead) > 8) {
      const double *fit = strength + BENCH;
      double week = strength[WEEK];
      if (rng.u() < bench(fit, week, t, lead) -
                        bench(fit, week, t, lead > 0 ? 7 : -7))
        role = RESTING;
    }
  }
};

struct Game {
  RNG r;
  const double *table, *strength, *accuracy;
  const int *s;
  int *out;
  int16_t *log;
  Quarterback qb[2];
  RNG substitutions;
  // t counts seconds left in the half or overtime. Both f (yards to goal)
  // and y (yards to a first down) decrease as the offense advances.
  int count = 0, team = 0, half = 0, t = 0, f = 0, y = 0, d = 0, drive = 0,
      pts[2] = {}, to[2] = {};
  int otposs = 0; // possessions of overtime that are over
  bool done = false, conceded = false, overflow = false, untimed = false;
  double passBias[2], skill[2], pace;
  // The packed fit starts with play outcomes, fourth-down choices, pass
  // depths, and yards after catch, in the order built by parameters().
  const double *timing() const {
    return table + 144 * 490 + 3200 + 4 * 20 * 99 * 4 * 81 + 36 * 21 * 17 * 80;
  }
  const double *durations() const { return timing() + 640; }
  double gap(int row) { return timing()[704 + 128 * row + int(r.u() * 128)]; }
  int margin() { return pts[team] - pts[1 - team]; }
  void record(int type, int gain, int td = 0, int fum = 0, int lost = 0,
              int special = 0, int kick = 0, int made = 0, int blocked = 0) {
    if (count >= 384) {
      done = true;
      overflow = true;
      return;
    }
    auto &passer = qb[team];
    // Spikes, tries, and returns can bypass the usual pre-snap check in play().
    if (type == SPIKE || type == TRY || type == RETURN)
      passer.before(half, t, drive, margin(), strength, substitutions);
    int16_t *z = log + count++ * FIELDS;
    int fields[] = {team, half, t,  margin(), d,    y,       f,    drive,
                    type, gain, td, fum,      lost, special, kick, made, passer.role, blocked};
    if (passer.wait > 0 && (type <= SCRAMBLE || type == KNEEL || type == SPIKE))
      --passer.wait;
    for (int j = 0; j < FIELDS; j++)
      z[j] = fields[j];
  }
  void reset(int field) {
    f = max(1, min(99, field));
    d = 1;
    y = min(f, 10);
  }
  void change(int field) {
    if (half == 2) {
      ++otposs;
      if (pts[0] != pts[1] &&
          (otposs >= 2 || (s[0] < 2025 && std::abs(pts[0] - pts[1]) >= 6) ||
           margin() < 0))
        done = true;
    }
    team = 1 - team;
    drive++;
    conceded = false;
    reset(field);
  }
  const double *comeback() const { return timing() + 704 + 6 * 128 + 274; }
  const Runbacks &runs() const {
    return *reinterpret_cast<const Runbacks *>(table + FITTED);
  }
  // Changes near the offense's own goal line, in the order of `backed_up` in
  // parameters().
  const double *backedUp() const { return table + FITTED - 6; }
  int runback(int kind, int togo) { return runs().yards(kind, togo, r.u()); }
  // How deep a desperate throw at the end zone goes.
  int heave() {
    return int(clip(std::round(min(f, 60) + 5 * r.noise()), 1, min(f + 7, 65)));
  }
  void kickoff() {
    if (half == 1 && t > 0 && t <= 120 && margin() < 0) {
      const double *a = comeback() + 12;
      spend(int(clip(std::round(a[4] + 1.4 * r.noise()), 0, 8)));
      if (r.u() < a[0]) {
        ++drive;
        reset(int(std::round(a[1] + 6 * r.noise())));
      } else
        change(int(std::round(a[2] + a[3] * r.noise())));
      return;
    }
    change(75);
    if (t > 0 && !done)
      receive();
  }
  // The side with the ball receives a deep kickoff.
  void receive() {
    auto &k = runs();
    reset(s[0] >= 2025 ? 65 : s[0] == 2024 ? 70 : 75);
    if (r.u() < k.kickoffReturned) {
      int own = int(std::round(k.tenth(k.caught, r.u())));
      field(101, ON_KICKOFF + (own >= 0) + (own >= 5), KICKOFF_TIME,
            min(100 - own, 110), k.kickoffLost);
    }
  }
  // The side with the ball runs back a kick it took `togo` yards from scoring.
  void field(int stat, int kind, int time, int togo, double drop) {
    int yards = runback(kind, togo), spot = togo - yards;
    bool scored = spot == 0;
    bool lost = !scored && spot < 100 && r.u() < drop;
    if (scored || lost)
      record(RETURN, yards, scored, lost, lost, stat);
    spend(runs().lasting(time, yards, r.noise()));
    if (scored)
      scoreTD(false);
    else if (lost)
      change(100 - spot);
    // A kick not brought out of the end zone keeps its touchback spot.
    else if (spot < 100)
      reset(spot);
  }
  // The side without the ball scores on a blocked kick or a failed try.
  void takeBack(int stat) {
    team = 1 - team;
    record(RETURN, 0, stat == 93, 0, 0, stat);
    team = 1 - team;
  }
  void punt() {
    auto &k = runs();
    if (r.u() < k.puntBlocked) {
      const double *loss = k.blockedPuntLoss;
      int spot = f + max(0, int(std::round(loss[0] + loss[1] * r.noise())));
      bool scored = r.u() < k.blockedPuntScored, safety = !scored && spot >= 100;
      record(PUNT, 0, 0, 0, 0, safety ? 98 : 0, 0, 0, true);
      spend(k.lasting(DEAD_PUNT_TIME, 0, r.noise()));
      if (scored) {
        takeBack(93);
        scoreTD(true);
      } else if (safety)
        scoreSafety();
      else
        change(100 - spot);
      return;
    }
    record(PUNT, 0);
    auto &from = k.punt(f);
    double u = r.u();
    bool touchback = u < from.touchback;
    if (!touchback && u < from.touchback + from.returned) {
      int landed = from.landing(f, true, r.u()), kicked = f - landed;
      change(100 - landed);
      if (!done)
        field(102, ON_PUNT + (kicked >= 45) + (kicked >= 52), PUNT_TIME,
              100 - landed, k.puntLost);
      return;
    }
    int landed = touchback ? 0 : from.landing(f, false, r.u());
    spend(k.lasting(DEAD_PUNT_TIME, f - landed, r.noise()));
    change(touchback ? 80 : 100 - landed);
  }
  // A live play can cross the two-minute warning. Between plays wait()
  // stops there. Both functions stop at the quarter boundary.
  void spend(int seconds) {
    int floor = (half < 2 && t > 900) ? 900 : 0;
    t = max(floor, t - seconds);
  }
  void scoreTD(bool defensive) {
    int who = team ^ int(defensive);
    pts[who] += 6;
    if (half == 2 && (defensive || otposs > 0 || s[0] < 2025) &&
        pts[who] > pts[1 - who]) {
      done = true;
      return;
    }
    team = who;
    tryAndKick();
  }
  void scoreSafety() {
    pts[1 - team] += 2;
    change(65);
  }
  void tryAndKick() {
    int l = margin();
    bool skip = half == 1 && t <= 0 && (l > 0 || l < -2);
    if (!skip) {
      bool late = half > 0 && t < 540;
      double two = late ? ((l == -2 || l == -5 || l == 1 || l == 5 || l == 12)
                               ? .93
                               : ((l == -8 || l == -4) ? .36 : .015))
                        : .04;
      // Only an answering touchdown leaves a team behind in overtime. Down one,
      // all five teams so far went for two: .86 adds one to each side of that
      // count. Down two, a kick would lose.
      if (half == 2 && l < 0)
        two = l == -1 ? .86 : 1;
      bool returned;
      if (r.u() < two) {
        bool ok = r.u() < .47;
        record(TRY, 0, 0, 0, 0, ok ? (r.u() < .62 ? 2 : 3) : 1);
        pts[team] += 2 * ok;
        returned = !ok && r.u() < runs().failedTwoReturned;
      } else {
        double u = r.u();
        bool ok = u < .945, blocked = u > 1 - runs().extraPointBlocked;
        record(TRY, 0, 0, 0, 0, 0, 0, ok, blocked);
        pts[team] += ok;
        returned = blocked && r.u() < runs().blockedTryReturned;
      }
      if (returned) {
        takeBack(206);
        pts[1 - team] += 2;
      }
    }
    kickoff();
  }
  void wait(int seconds) {
    int after = t - seconds;
    if (half < 2 && t > 900)
      after = max(after, 900);
    if (t > 120)
      after = max(after, 120);
    t = max(0, after);
  }
  void play() {
    untimed = false;
    int us = team, opp = 1 - us, l = margin(), left = t;
    bool last = half != 0;
    bool chase = last && l < 0;

    bool drain = last && l > 0 && t <= 210;
    int yardKick = f + 18;
    // Defenses sometimes leave timeouts unused. A kneel without a
    // response carries that decision through the rest of the series.
    bool kneel = false;
    double stop = 0;
    if (half == 1 && drain && t <= 40 * (4 - d) && (f <= 95 || conceded)) {
      int extra = t - 40 * (4 - d - to[opp]);
      int band = (l > 3) + (l > 8) + (l > 11) + (l > 16);
      int risk = (extra > 0) + (extra > 42);
      auto rate = durations() + 12 + 2 * (band * 3 + risk);
      kneel = conceded || r.u() < rate[0];
      stop = conceded ? 0 : rate[1];
    } else if (half == 2 && drain && t <= 120 && f <= 95 &&
               t <= 40 * (4 - d - to[opp]) - 2) {
      kneel = r.u() < .994;
      stop = 1;
    } else if (!last && t <= 40 && f > 55 && f <= 97 && d < 4) {
      kneel = r.u() < logistic((11. - t) / 4.6 + (f - 71) * .055) *
                          logistic((f - 62.) / 3.5);
    }
    bool needTD = last && l <= -4 && l >= -8 && t < 115;
    bool kickUseful = !last || l >= -3 || (l <= -9 && l >= -11) || l <= -17;
    // Reserve time for a winning or tying field goal. A timeout lets
    // the offense run down the clock without surrendering the kick.
    bool range = yardKick <= 59 && kickUseful;
    bool setting = range && t <= 40 && (!last || (l >= -3 && l <= 0));
    bool winner = last && l >= -2 && l <= 0;
    bool mustGo = chase && t < 115 && (!kickUseful || f > 49);
    int type = -1;
    const double *a = strength + us * 12;
    qb[us].before(half, t, drive, l, strength, substitutions);
    const double *relief = qb[us].role == STARTER ? nullptr : strength + PASS + 5 * us;
    if (kneel)
      type = KNEEL;
    const double *hurry = timing() + 704 + 6 * 128;
    if (type < 0 && setting && d == 4)
      type = FG;
    // The next score wins, so a team in range has no reason to wait for fourth
    // down, or to risk a pass.
    bool sudden = half == 2 && otposs > 0 && l == 0;
    const double *extra = comeback() + 17 + 106 + 87 + 168 + 54 + 256;
    if (type < 0 && sudden && d < 4 && f <= 35 &&
        r.u() < (t > 20 ? logistic(extra[0] + extra[1] * (d - 2) +
                                   extra[2] * (f - 25) / 10)
                        : extra[6]))
      type = FG;
    if (type < 0 && d < 4 && t <= 40 && f <= 56 &&
        (!last || (l >= -3 && l <= 0))) {
      if ((f <= 41 && t <= 4) ||
          r.u() < kickNow(hurry + 92, t, min(1, half), l, f, to[us]))
        type = FG;
      else if (half == 2 && !sudden && setting && winner && f < 33 &&
               to[us] > 0 && t > 10 && r.u() < .77)
        type = KNEEL;
    }
    std::optional<Finish> finish;
    const double *closeTable = comeback() + 17;
    if ((half == 1 || sudden) && winner && f <= 56 && t <= 150) {
      finish.emplace(closeTable, f, t, d, y, to[us], to[opp], l);
      if (type < 0 && d < 4 && f <= 41) {
        if (t <= 5 || (!to[us] && t <= 9))
          type = FG;
        else if (t >= 8 && f <= 35 && (to[us] || t >= 19) &&
                 r.u() < finish->kneel)
          type = KNEEL;
      }
    }
    bool twoScores = half == 1 && l <= -9 && l >= -11 && t <= 120;
    if (type < 0 && twoScores && f <= 50) {
      double x[] = {1.,
                    t / 60.,
                    min(t, 30) / 10.,
                    double(d == 1),
                    double(d == 2),
                    double(d == 4),
                    double(d == 4) * t / 60.,
                    min(y, 20) / 10.,
                    double(to[us] == 0),
                    (f - 25) / 15.,
                    max(f - 33, 0) / 5.,
                    max(12 - f, 0) / 6.};
      double v = 0;
      for (int i = 0; i < 12; ++i)
        v += x[i] * comeback()[i];
      if (r.u() < logistic(v))
        type = FG;
    }
    bool decided = half == 1 && std::abs(l) >= 17 && t <= 120;
    const double *plan = closeTable + 106 + 87 + 168;
    if (type < 0 && d == 4 && decided) {
      double kick = yardKick <= 65 ? largeMargin(plan, 1, t, f, d, y, l) : 0;
      double punt = f > 35 ? largeMargin(plan, 2, t, f, d, y, l) : 0;
      double u = r.u();
      if (u < kick)
        type = FG;
      else if (u < kick + punt)
        type = PUNT;
    }
    if (type < 0 && d == 4 && !twoScores && !decided) {
      const double *fourth = table + 144 * 490 + 2 * (16 * f + min(15, y));
      double attempt = fourth[0];
      if (half < 2 && t > 120) {
        double w = clip((t - 120.) / 40, 0, 1);
        attempt =
            shiftOdds(attempt, w * fourthChoice(hurry + 178, half, t, f, y, l));
      }
      double reach = fourth[1];
      if (yardKick > 68)
        reach = 0;
      if (last && l > 0 && t < 180)
        attempt *= .6;
      if (chase && t < 260)
        attempt = max(attempt, 1 - (t - 100) / 200.);
      if (mustGo)
        attempt = 1;
      if (last && l >= -3 && l <= 0 && t < 100 && yardKick < 61)
        attempt = .018;
      if (!last && t < 20 && yardKick <= 74)
        attempt = 1 - reach;
      if (!last && t <= 12 && yardKick > 74)
        attempt = (f > 65 ? .16 : .6);
      if (last && t < 75 && l >= -3 && l <= 0 && yardKick <= 63) {
        attempt = clip((yardKick - 58) * .11, .005, .55);
        reach = 1;
      }
      if (t <= 12 && ((last && l <= 0) || (!last && yardKick <= 74)))
        attempt = 1;
      if (sudden && f < 40)
        attempt = .005;
      if (t <= 12 && (!last || l <= 0) && kickUseful && yardKick <= 74)
        attempt = 1 - logistic((69.5 - yardKick) / 1.6);
      // The need to answer a deficit does not force a fourth-down
      // conversion when a field goal itself catches the opponent.
      if (half == 1 && l >= -3 && l <= 0 && t <= 180 && t > 12 && f <= 47) {
        double strength = clip((180. - t) / 60, 0, 1);
        double pressure = logistic((t - 105.) / 16) * logistic((2.5 - y) / .85);
        double go = .012 + .23 * pressure;
        double outside = logistic((f - 42.) / 1.55);
        if (l < 0)
          go += (1 - go) * outside;
        else
          go += (1 - go) * outside * clip(fourth[0] + .24, .2, .96);
        attempt += strength * (go - attempt);
        reach += strength * ((l < 0 ? 1. : 1. - outside * .85) - reach);
      }
      if (r.u() > attempt)
        type = (t <= 12 && yardKick <= 74 && (!last || l <= 0)) || r.u() < reach
                   ? FG
                   : PUNT;
    }
    // An overtime reply ends the game on loss of possession. A field
    // goal is an option only if it can catch the team that scored first.
    if (half == 2 && l < 0 && (type == PUNT || (type == FG && l < -3)))
      type = -1;
    if (type == FG) {
      double prob = accuracy[us * 120 + min(119, yardKick)];
      // Blocks do not depend on the kicker. They are some of his misses, so the
      // better he is, the more of those they are.
      double u = r.u();
      bool ok = u < prob;
      bool blocked =
          !ok &&
          u > 1 - runs().fieldGoalBlocked[(yardKick >= 40) + (yardKick >= 50)];
      bool scored = blocked && r.u() < runs().blockedKickScored;
      record(FG, 0, 0, 0, 0, 0, yardKick, ok, blocked);
      // Misses isolate kick duration because no kickoff follows.
      spend(int(
          clip(std::round(2.12 + .051 * yardKick + .76 * r.noise()), 3, 7)));
      if (ok) {
        pts[us] += 3;
        kickoff();
      } else if (scored) {
        takeBack(93);
        scoreTD(true);
      } else
        change(blocked ? 100 - f : min(80, 100 - f - 8));
      return;
    }
    if (type == PUNT) {
      punt();
      return;
    }
    double near = std::exp((f - 100) / 5.);
    if (type < 0 && r.u() < .069) {
      bool benefit = r.u() < .47;
      bool safety = !benefit && r.u() < near * backedUp()[5];
      int move = benefit ? min(f > 1 ? f - 1 : 0, r.u() < .75 ? 5 : 15)
                         : -min((100 - f) / 2, r.u() < .7 ? 5 : 10);
      record(PENALTY, move, 0, 0, 0, safety ? 98 : 0);
      if (safety) {
        spend(5);
        scoreSafety();
        return;
      }
      int interval = int(std::round(gap(t > (last ? 300 : 120) ? 4 : 5)));
      if (interval <= 7)
        spend(interval);
      else
        wait(min(40, interval + (!last && t > 120 ? 2 : 0)));
      // A foul by the defense on a play that runs out the clock gives the
      // offense another. No play lasts more than about 13 seconds, so from
      // further out the time ran off between plays instead.
      untimed = benefit && t <= 0 && left <= 13 && (!last || l <= 0);
      f -= move;
      y -= move;
      if (y <= 0 || (benefit && r.u() < .55))
        reset(f);
      return;
    }
    const double *row =
        table + 490 * ((min(d, 3) - 1) * 48 + 8 * dist(y) + zone(f));
    // A throw to the sideline competes with a last shot. The need
    // for an intermediate play depends on how far the kick would be.
    bool desperation =
        !decided && t <= 15 && (!last || l <= 0) && f > 20 &&
        r.u() < logistic((3.8 + .035 * max(f - 42, 0) + .9 * needTD +
                          .35 * (to[us] == 0) - t) /
                         .82);
    int air = -99, after = 0;
    bool untargeted = false;
    auto pressure = closeTable + 106;
    bool closeLoss = half == 1 && l >= -8 && l < 0;
    double urgentWeight = closeLoss ? clip((90. - t) / 30, 0, 1) : 0;
    double fastThrow = urgentWeight ? logistic((22. - t) / 4) : 0;
    bool shortFinal = false;
    double lateralLoss = 0;
    double mobility = relief ? relief[4] : strength[MOBILITY + us];
    if (type < 0) {
      double scramble = row[5], risk = 0;
      double run = row[0];
      if (t > 120 && half < 2) {
        strategy(hurry + 198, d, half, t, f, y, l, run, scramble, risk);
        if (!last)
          run = shiftOdds(run, .032);
      } else
        run += .026 + clip(l * .004, -.07, .07) + .07 * (d == 4 && y == 1);
      run += passBias[us] * 4 * run * (1 - run);
      // The pace model below has its own terms for field position.
      if (t > 120)
        run = shiftOdds(run, near * backedUp()[0]);
      if (t <= 300) {
        Pace choice(timing(), t, half, l, f, d, y, to[us], to[opp], 0, 0);
        double w = clip((300. - t) / 70, 0, 1);
        double runLogit = choice.mean(0);
        if (half == 1 && l < 0 && l >= -8 && t < 120)
          runChoice(hurry + 146, t, f, d, l, to[us], y, runLogit, scramble);
        double prob = logistic(runLogit);
        run += w * (prob + passBias[us] * 4 * prob * (1 - prob) - run);
      }
      if (finish && d < 4) {
        double weight =
            clip((150. - t) / 30, 0, 1) * clip((56. - f) / 10, 0, 1);
        run += weight * (finish->run - run);
      }
      if (sudden && d < 4 && f <= 35)
        run = logistic(extra[3] + extra[4] * (d - 2) + extra[5] * (f - 25) / 10);
      if (decided && l < 0 && d < 4)
        run = largeMargin(plan, 0, t, f, d, y, l);
      if (desperation)
        run = 0;
      if (r.u() < clip(run, 0, .98))
        type = RUSH;
      else {
        double u = r.u();
        scramble = shiftOdds(scramble, mobility);
        double sack = row[4] * clip(a[4] / 2.5, .65, 1.4);
        if (relief)
          sack = shiftOdds(sack, relief[2]);
        sack = shiftOdds(sack, near * backedUp()[1]);
        if (desperation && closeLoss) {
          bool shot = r.u() < logistic((57. - f) / 6 + pressure[38] +
                                       pressure[39] * (f - 57.) / 10 +
                                       pressure[40] * (t - 4));
          auto rate = pressure + 41 + 3 * shot;
          if (u < sack)
            type = SACK;
          else if (u < sack + scramble)
            type = SCRAMBLE;
          else {
            double choice = r.u();
            type = choice < rate[0]             ? PICK
                   : choice < rate[0] + rate[1] ? CATCH
                                                : MISS;
            shortFinal = !shot;
            lateralLoss = rate[2];
            if (shot) {
              air = heave();
              if (type == CATCH && air >= f && r.u() < .5)
                air = max(1, f - 1 - int(7 * r.u()));
            } else {
              air = int(clip(std::round(8 + 7 * r.noise()), -6, .6 * f));
              if (type == CATCH)
                after =
                    int(clip(std::round(-1 + 8 * r.noise()), -30, f - 1 - air));
            }
          }
        } else if (desperation) {
          if (u < .054)
            type = SACK;
          else if (u < .169) {
            type = PICK;
            air = heave();
          } else if (u < .169 + scramble)
            type = SCRAMBLE;
          else if (u < .339 + scramble)
            type = CATCH;
          else
            type = MISS;
        } else if (u < sack)
          type = SACK;
        else if (u < sack + scramble)
          type = SCRAMBLE;
        else {
          const double *throws = table + 144 * 490 + 3200;
          int state = ((d - 1) * 20 + min(y, 20) - 1) * 99 + f - 1;
          const double *depth = throws + state * 4 * 81;
          int q;
          double pick, comp;
          double uDepth = r.u();
          if (relief)
            uDepth = shiftOdds(uDepth, relief[3]);
          if (t < 120 && (half == 0 || (half == 1 && l <= 0))) {
            Hurry play(hurry, t, half, l, f, to[us]);
            double shift[5] = {};
            if (urgentWeight) {
              double v[] = {1.,
                            fastThrow,
                            fastThrow * (!to[us]),
                            double(l <= -4),
                            fastThrow * (l <= -4),
                            fastThrow * (f > 40),
                            double(d == 4),
                            double(!to[us])};
              for (int k = 0; k < 8; ++k)
                for (int j = 0; j < 5; ++j)
                  shift[j] += urgentWeight * v[k] * pressure[47 + 5 * k + j];
            }
            q = play.depth(depth, f, uDepth, shift);
            pick = play.adjust(depth[81 + q], q - 15, f, 60);
            comp = play.adjust(depth[162 + q], q - 15, f, 76);
          } else {
            q = std::lower_bound(depth, depth + 81, uDepth) - depth;
            pick = depth[81 + q];
            comp = depth[162 + q];
          }
          air = q - 15;
          if (urgentWeight) {
            double x[] = {1.,
                          fastThrow,
                          double(!to[us]),
                          double(l <= -4),
                          double(d == 4),
                          air / 25.,
                          double(air >= f),
                          double(air <= 2),
                          fastThrow * (air >= f),
                          fastThrow * (!to[us]),
                          fastThrow * (f > 40),
                          fastThrow * (l <= -4)};
            double a = 0, b = 0;
            for (int k = 0; k < 12; ++k) {
              a += x[k] * pressure[k];
              b += x[k] * pressure[12 + k];
            }
            pick = shiftOdds(pick, urgentWeight * a);
            comp = shiftOdds(comp, urgentWeight * b);
          }
          pick = shiftOdds(pick, risk) * clip(a[3] / .78, .55, 1.55);
          // Apply the same game-level skill shock on a probability scale
          // that shrinks near the boundaries.
          comp = clip(comp + 4.9 * skill[us] * comp * (1 - comp), 0, 1);
          if (relief) {
            comp = shiftOdds(comp, relief[0]);
            pick = shiftOdds(pick, relief[1]);
          }
          comp = shiftOdds(comp, near * backedUp()[2]);
          if (r.u() < pick)
            type = PICK;
          else if (r.u() < comp) {
            type = CATCH;
            if (air < f) {
              int code = (max(-10, min(25, air)) + 10) * 21 +
                         max(-5, min(15, y - air)) + 5;
              const double *stop =
                  throws + 4 * 20 * 99 * 4 * 81 + 80 * 17 * code;
              double quantile = r.u();
              for (after = -4; after < min(f - air, 75); ++after) {
                int remaining = min(f - air - after, 17);
                double prob = stop[(remaining - 1) * 80 + after + 4];
                if (t < 120 && (half == 0 || (half == 1 && l <= 0))) {
                  double e = std::exp(-t / 30.);
                  double x[] = {1.,
                                double(after == 0),
                                double(after <= 0),
                                double(after >= 4),
                                double(air <= 0),
                                double(air >= 10),
                                double(half),
                                double(to[us] == 0),
                                double(!to[us] && after == 0),
                                double(half * (l <= -4)),
                                double(half * (l >= -3)),
                                e,
                                e * (to[us] == 0),
                                min(after, 20) / 10.,
                                double(f - air <= 10),
                                double(half * (l >= -3) * (to[us] == 0))};
                  double b = 0;
                  for (int j = 0; j < 16; ++j)
                    b += hurry[258 + j] * x[j];
                  if (urgentWeight) {
                    double a[] = {1.,
                                  x[1],
                                  x[2],
                                  x[3],
                                  x[4],
                                  x[5],
                                  x[7],
                                  x[8],
                                  x[9],
                                  fastThrow,
                                  fastThrow * (!to[us]),
                                  x[13],
                                  x[14],
                                  x[15]};
                    double v = 0;
                    for (int j = 0; j < 14; ++j)
                      v += a[j] * pressure[24 + j];
                    b += urgentWeight * (v - b);
                  }
                  prob = shiftOdds(prob, b * clip((120. - t) / 30, 0, 1));
                }
                if (quantile <= prob)
                  break;
                quantile = (quantile - prob) / (1 - prob);
              }
            }
          } else {
            type = MISS;
            untargeted = r.u() < depth[243 + q];
          }
        }
      }
    }
    bool live =
        type == RUSH || type == SCRAMBLE || type == CATCH || type == SACK;
    int gain = type == KNEEL ? -1 : 0;
    if (type == CATCH && air != -99) {
      gain = max(f - 100, min(f, air + after));
    } else if (live) {
      int bin = type == RUSH ? 0 : type == CATCH ? 1 : type == SACK ? 2 : 3;
      const double *cdf = row + 6 + 121 * bin;
      double quantile = r.u();
      // Frequent scramblers also gain more yards per scramble, a weaker effect.
      if (type == SCRAMBLE)
        quantile = shiftOdds(quantile, .35 * mobility);
      // Runners and passers get the ball out of their own end zone if they can,
      // so shift the chance of losing the 100 - f yards to it. Outcomes on either
      // side of that loss keep their proportions.
      if ((type == RUSH || type == SACK) && f >= 80) {
        double behind = cdf[f - 80];
        double shift = type == RUSH ? near * backedUp()[3]
                                    : (100 - f) * backedUp()[4];
        double safety = shiftOdds(behind, shift);
        quantile = quantile < safety
                       ? quantile / safety * behind
                       : behind + (quantile - safety) / (1 - safety) * (1 - behind);
      }
      int v = std::lower_bound(cdf, cdf + 121, quantile) - cdf;
      gain = v >= 120 ? f : min(v - 20, f - 1);
      if ((finish || sudden) && type == RUSH && d < 4 && f <= 38 &&
          r.u() < (sudden ? 1 : clip((150. - t) / 30, 0, 1)) *
                      clip((39. - f) / 6, 0, 1)) {
        const double *cut = closeTable + 72;
        gain = min(f, int(std::lower_bound(cut, cut + 34, r.u()) - cut) - 8);
        // Going down short of the goal line can deny the opponent a reply.
        if (!sudden && gain == f && f <= 12 && left <= 40 * (4 - d - to[opp]) &&
            r.u() < .88)
          gain = f - 1;
      }
      if (type == CATCH && desperation) {
        double td = .052 * std::exp(-max(0, f - 35) / 12.);
        gain = r.u() < td ? f : min(f - 1, max(0, int(17 + 14 * r.noise())));
      }
      gain = max(gain, f - 100);
    }
    bool touchdown = gain == f;
    double fumble = type == SACK ? .13 : type == CATCH ? .011 : .015;
    double lose = .49;
    if (type == RUSH) {
      // Aborted exchanges cluster at zero yards and are more often
      // recovered by the offense. Sneaks also produce many stops at zero.
      if (gain == 0) {
        fumble = y == 1 ? .05 : .095;
        lose = .32;
      } else
        fumble = gain < 0 ? .02 : .007;
    }
    bool fum = live && !touchdown && r.u() < fumble;
    bool lost = fum && r.u() < lose;
    if (shortFinal && type == CATCH && r.u() < lateralLoss)
      fum = lost = true;
    bool intercepted = type == PICK;
    bool turnover = intercepted || lost;
    int togo = 100 - f + (intercepted ? air : gain), back = 0;
    if (turnover)
      back = runback(intercepted ? ON_PICK + (air >= 5) + (air >= 15) + (air >= 25)
                     : type == SACK ? ON_SACK
                                    : ON_FUMBLE,
                     togo);
    bool returnTD = turnover && back >= togo;
    bool safety = !turnover && f - gain >= 100;
    // A teammate can pick the fumble up and score.
    bool rescued = fum && !lost && !safety && r.u() < runs().keptFumbleScored;
    record(type, gain, touchdown, fum, lost,
           untargeted ? -1
           : returnTD ? (intercepted ? 103 : 104)
           : safety   ? 98
           : rescued  ? 63
                      : 0);
    int secs =
        type == KNEEL
            ? 2
            : max(3, int(std::round((type == CATCH      ? 5.1
                                     : type == SACK     ? 6.4
                                     : type == SCRAMBLE ? 6.8
                                                        : 4.6) +
                                    .11 * max(0, gain) + 1.25 * r.noise())));
    if (intercepted)
      secs = max(3, runs().lasting(PICK_TIME, back, r.noise()));
    else if (lost)
      secs = max(3, runs().lasting(FUMBLE_TIME, back, r.noise()));
    else if (type == MISS) {
      auto b = durations();
      secs =
          max(3, int(std::round(b[0] + b[1] * max(0, air) + b[2] * r.noise())));
    }
    if (desperation)
      secs += 3;
    if (type == CATCH)
      secs = max(secs, 3 + int(max(0, gain) * .116));
    spend(secs);
    if (touchdown || returnTD || rescued) {
      scoreTD(returnTD);
      return;
    }
    if (safety) {
      scoreSafety();
      return;
    }
    if (turnover) {
      // A pick in the end zone that stays there is a touchback.
      change(togo - back >= 100 ? 80 : togo - back);
      return;
    }
    int prev = f, down = d, distance = y;
    f -= gain;
    y -= gain;
    if (y <= 0)
      reset(f);
    else if (++d == 5) {
      change(100 - f);
      return;
    }
    if (type == MISS || t <= 0)
      return;
    if ((left > 900 && t <= 900 && half != 2) || (left > 120 && t <= 120))
      return;
    if (type == KNEEL) {
      if (!last) {
        wait(40);
        return;
      }
      if (drain) {
        if (to[opp] && r.u() < stop) {
          --to[opp];
          return;
        }
        conceded = true;
      }
      if (finish && to[opp] && r.u() < finish->defense) {
        --to[opp];
        return;
      }
      if (finish && !to[us] && t <= 40) {
        wait(max(0, t - 5));
        return;
      }
      if ((finish || (setting && winner)) && to[us] && t <= 40) {
        --to[us];
        t = min(t, 3);
        return;
      }
      wait(40);
      return;
    }
    Pace c(timing(), left, half, l, prev, down, distance, to[us], to[opp], type,
           gain);
    bool urgent = half == 1 && l >= -8 && l < 0 && left <= 80;
    auto chance = [&](int j) {
      return urgent ? stopChance(c, hurry + 104, j, left, type, gain, to[us],
                                 down, distance, l, prev)
                    : c.prob(j);
    };
    if (left <= (last ? 300 : 120) && type != SACK && r.u() < chance(1))
      return;
    // Once the offense is in range, preserve the chance to kick.
    // A defensive timeout may instead force another play.
    if (finish && f <= 41 && left <= 120) {
      bool protect = f <= 32 || d == 4 || t <= 16;
      if (protect && to[opp] && t > 6 && r.u() < finish->defense) {
        --to[opp];
        return;
      }
      if (to[us] && t <= 40 && (protect || t <= 10)) {
        --to[us];
        t = min(t, 3);
        return;
      }
      if (!to[us] && t <= 40 && t >= 12 && protect && d == 4) {
        wait(max(0, t - 5));
        return;
      }
      if (protect && t > 40 && f <= 30 && to[us] && r.u() < .86) {
        wait(37);
        return;
      }
    }
    if (setting && winner && f <= 34 && to[us] && to[opp] == 0 && t <= 39) {
      --to[us];
      t = min(t, 3);
      return;
    }
    // Before halftime the kicking team can leave just enough time for
    // one kick. A defensive timeout can preserve the return possession.
    if (!last && t <= 39 && f <= 41 && to[us] && (d == 4 || t <= 6)) {
      if (to[opp] && r.u() < chance(3))
        --to[opp];
      else {
        --to[us];
        t = min(t, 3);
      }
      return;
    }
    if (urgent && l >= -3 && f <= 41 && to[us] && t <= 12) {
      --to[us];
      if (winner && to[opp] == 0)
        t = min(t, 3);
      return;
    }
    if (decided && l > 0) {
      if (to[opp] && r.u() < c.prob(3)) {
        --to[opp];
        return;
      }
      wait(int(clip(43 + 2 * r.noise() - secs, 28, 40)));
      return;
    }
    if (left <= 120 && to[us] && r.u() < chance(2)) {
      --to[us];
      if (d == 4 && f <= 41 && kickUseful && t <= 39 && (!last || winner) &&
          to[opp] == 0)
        t = min(t, 3);
      return;
    }
    if ((left <= 120 || (half != 1 && left <= 200)) && to[opp] &&
        r.u() < c.prob(3)) {
      --to[opp];
      return;
    }
    if (half == 1 && (left > 120 || l <= -17)) {
      Budget budget(pressure + 87, l, left, down, distance, prev, to[us],
                    to[opp], type, gain);
      if (left > 120) {
        if (to[us] && r.u() < budget.chance(0))
          --to[us];
        else if (to[opp] && r.u() < budget.chance(1)) {
          --to[opp];
          if (l > 0 && left <= 450)
            return;
        }
        // The general pace model would count defensive timeouts again.
        if (l > 0 && left <= 450) {
          int band = 2 * (left > 300) + (type == RUSH);
          double gap = plan[54 + 64 * band + int(r.u() * 64)];
          wait(int(clip(std::round(gap) - secs, 0, 40)));
          return;
        }
      } else {
        // In a three-score deficit a team may finish the game
        // in bounds even with timeouts in hand.
        if (left <= 45 && t <= 40 && r.u() < budget.chance(3)) {
          wait(40);
          return;
        }
        if (left > 45 && r.u() < budget.chance(2)) {
          wait(int(clip(36 + 5 * r.noise() - secs, 17, 40)));
          return;
        }
        wait(int(clip(17 + 4 * r.noise() - secs, 6, 24)));
        return;
      }
    }
    // A rushed snap may fail to beat the clock. Sample the lineup
    // time only once, without a second independent expiry decision.
    if (urgent && left <= 40) {
      bool spike = d < 4 && r.u() < chance(4);
      double assembly = (spike ? 6.6 : 9.8) + .135 * max(0, gain) +
                        (spike ? 1.6 : 3.1) * r.noise();
      wait(int(clip(std::round(assembly), spike ? 4 : 5, 24)));
      if (spike && t >= 2) {
        record(SPIKE, 0);
        ++d;
        --t;
      }
      return;
    }
    if (left <= 120 && d < 4 && t >= 7 && r.u() < chance(4)) {
      wait(int(clip(8. + .13 * max(0, gain) + 2 * r.noise(), 6, 19)));
      if (t > 0) {
        record(SPIKE, 0);
        ++d;
        --t;
      }
      return;
    }
    if (!urgent && left <= 50 && t <= 40 && r.u() < c.prob(5)) {
      wait(40);
      return;
    }
    // Only the portion of the snap-to-snap interval after the whistle
    // is subject to the play clock.
    double transition = clip((300. - left) / 60, 0, 1);
    bool fast = left <= 300 && (left < 25 || r.u() < c.prob(6));
    // After clipping to the play clock, the fit underestimates first-half
    // dropback intervals by about a second.
    double mean = c.mean(9) + double(!last && type != RUSH);
    if (transition > 0)
      mean += transition * (c.mean(fast ? 7 : 8) - mean);
    double sigma = left <= 240 ? (fast ? 4.4 : 4.8) : 6.1;
    if (left > 120 && half != 1) {
      if (to[us] && r.u() < .011)
        --to[us];
      else if (to[opp] && r.u() < .005)
        --to[opp];
    }
    double residual = gap(type == RUSH    ? 0
                          : type == CATCH ? 1
                          : type == SACK  ? 2
                                          : 3) +
                      strength[24 + us];
    double noise = residual * (1 - transition) + transition * sigma * r.noise();
    int lag =
        int(std::round(mean + (1 - transition * .65) * pace + noise)) - secs;
    // The offense can drain the clock even if fourth down is next.
    if (last && l > 0 && left <= 120 && to[opp] == 0 && t <= 40)
      lag = 40;

    wait(min(40, max(fast ? 6 : 12, lag)));
  }
  // A forecast may start after the offense has already lined up to spike.
  // No assembly time remains at this point. Later spikes include that cost.
  void openingSpike() {
    int l = margin();
    if (t < 2 || t > 120 || d > 3 || (half == 1 && l > 0))
      return;
    int o = to[team];
    double x[] = {1.,
                  double(d == 1),
                  double(d == 2),
                  min(y, 20) / 10.,
                  f / 60.,
                  min(30, t) / 30.,
                  t / 60.,
                  10. / (t + 1),
                  double(o == 0),
                  o / 3.,
                  double(half),
                  double(half == 1 && l >= -3),
                  double(f <= 40),
                  double(f <= 10),
                  (d == 1) * t / 60.,
                  double(t <= 10 && f < 45)};
    double v = 0;
    for (int j = 0; j < 16; ++j)
      v += durations()[42 + j] * x[j];
    if (r.u() < logistic(v)) {
      record(SPIKE, 0);
      ++d;
      --t;
    }
  }
  void simulate() {
    int start = s[1], open = start < 0 ? int(r.u() < .5) : s[4];
    pts[0] = s[8];
    pts[1] = s[9];
    pace = 1.45 * r.noise();
    for (int j = 0; j < 2; j++) {
      const double *a = strength + j * 12;
      passBias[j] =
          clip(.70 * (a[5] / (a[0] + a[4] + a[5]) - .435), -.09, .09) +
          .038 * r.noise();
      skill[j] =
          clip(.16 * (a[1] / a[0] - 7) / 7, -.045, .045) + .032 * r.noise();
    }
    for (half = max(0, start); half <= (s[15] ? 2 : 1); half++) {
      bool current = half == start;
      if (half == 2 && pts[0] != pts[1] && !current)
        break;
      t = half == 2 ? 600 : 1800;
      conceded = false;
      team = half == 2 ? int(r.u() < .5)
             : half == 0
                 ? open
                 : (start < 0 ? 1 - open : (s[3] < 0 ? int(r.u() < .5) : s[3]));
      to[0] = to[1] = half == 2 ? 2 : 3;
      drive++;
      if (!current)
        receive();
      else {
        t = s[2];
        team = s[4];
        f = s[5];
        d = s[6];
        y = s[7];
        to[team] = s[10];
        to[1 - team] = s[11];
        if (s[12]) {
          if (half == 1 && margin() > 0 && !to[1 - team] && t < s[13])
            t = 0;
          else if (t < 100 && margin() <= 0 && to[team])
            to[team]--;
          else if (t < 145 && margin() > 0 && to[1 - team])
            to[1 - team]--;
          else
            wait(min(s[13], t < 100 && margin() <= 0 ? 14 : 32));
        } else if (s[14])
          openingSpike();
        otposs = s[17];
        // The winning score can come before word that the game is over. Where
        // a kickoff is next, change() settles whether it ends.
        if (half == 2 && s[16] != NEXT_KICKOFF && margin() > 0 &&
            (otposs > 0 || s[0] < 2025 || t <= 0))
          done = true;
        else if (s[16] == NEXT_TRY)
          tryAndKick();
        else if (s[16] == NEXT_KICKOFF)
          kickoff();
        untimed = s[16] == NEXT_UNTIMED;
      }
      while ((t > 0 || untimed) && !done)
        play();
      if (half == 1) {
        out[1] = pts[0];
        out[2] = pts[1];
      }
    }
    out[0] = count;
    out[3] = pts[0];
    out[4] = pts[1];
  }
};

// Only immutable, length-checked buffers cross the extension boundary.
// Return packed snaps rather than exposing the tail of a scratch buffer.
static PyObject *simulate(PyObject *, PyObject *args) {
  int n;
  unsigned long long seed;
  PyObject *tables, *goals, *chances, *situation, *changes;
  if (!PyArg_ParseTuple(args, "iKO!O!O!O!O!", &n, &seed, &PyBytes_Type, &tables,
                        &PyBytes_Type, &goals, &PyBytes_Type, &chances,
                        &PyBytes_Type, &situation, &PyBytes_Type, &changes))
    return nullptr;
  int state[18];
  double strength[WEEK + 1], accuracy[240];
  constexpr size_t cells = FITTED + sizeof(Runbacks) / sizeof(double);
  if (n < 1 || n > 1536 || PyBytes_GET_SIZE(tables) != cells * sizeof(double) ||
      PyBytes_GET_SIZE(goals) != sizeof strength ||
      PyBytes_GET_SIZE(chances) != sizeof accuracy ||
      PyBytes_GET_SIZE(situation) != sizeof state ||
      PyBytes_GET_SIZE(changes) != n * 4 * sizeof(int))
    return PyErr_Format(PyExc_ValueError, "invalid snap buffers");
  std::memcpy(state, PyBytes_AS_STRING(situation), sizeof state);
  std::memcpy(strength, PyBytes_AS_STRING(goals), sizeof strength);
  std::memcpy(accuracy, PyBytes_AS_STRING(chances), sizeof accuracy);
  // Keep these indices in sync with the state packed by Forecast.
  // Down, distance, and spot feed directly into table offsets.
  if (state[1] < -1 || state[1] > 2 || state[2] < 0 ||
      state[2] > (state[1] == 2 ? 600 : 1800) ||
      state[3] < -1 || state[3] > 1 || state[4] < 0 || state[4] > 1 ||
      state[5] < 1 || state[5] > 99 || state[6] < 1 || state[6] > 4 ||
      state[7] < 1 || state[7] > 99 || state[8] < 0 || state[8] > 999 ||
      state[9] < 0 || state[9] > 999 || state[10] < 0 || state[10] > 3 ||
      state[11] < 0 || state[11] > 3 || state[13] < 0 || state[13] > 40 ||
      state[16] < NEXT_DOWN || state[16] == 3 ||
      state[16] > NEXT_UNTIMED || state[17] < 0)
    return PyErr_Format(PyExc_ValueError, "invalid football state");

  const auto *table =
      reinterpret_cast<const double *>(PyBytes_AS_STRING(tables));
  try {
    std::vector<int> result(5 * n);
    std::vector<int16_t> plays;
    plays.reserve(n * 160 * FIELDS);
    int16_t log[384 * FIELDS];
    for (int i = 0; i < n; i++) {
      int *row = result.data() + 5 * i;
      int timing[4];
      std::memcpy(timing, PyBytes_AS_STRING(changes) + i * sizeof timing, sizeof timing);
      uint64_t stream = seed + uint64_t(i) * 0xd1342543de82ef95ULL;
      Game g{{stream},
             table,
             strength,
             accuracy,
             state,
             row,
             log,
             {{timing[0], timing[1]}, {timing[2], timing[3]}},
             {stream ^ 0x9e378a15445ad1f3ULL}};
      g.simulate();
      if (g.overflow)
        return PyErr_Format(PyExc_RuntimeError, "game exceeded snap capacity");
      plays.insert(plays.end(), log, log + row[0] * FIELDS);
    }
    return Py_BuildValue("y#y#", reinterpret_cast<const char *>(result.data()),
                         Py_ssize_t(result.size() * sizeof(int)),
                         reinterpret_cast<const char *>(plays.data()),
                         Py_ssize_t(plays.size() * sizeof(int16_t)));
  } catch (const std::bad_alloc &) {
    return PyErr_NoMemory();
  }
}
static PyMethodDef methods[] = {
    {"simulate", simulate, METH_VARARGS,
     "Return scores and plays for a block of games."},
    {nullptr}};
static PyModuleDef module = {PyModuleDef_HEAD_INIT, "_fantasy_snaps", nullptr,
                             -1, methods};
PyMODINIT_FUNC PyInit__fantasy_snaps() { return PyModule_Create(&module); }
