// Dials in the style of the New York Times' 2016 election needle. One team's side
// is the blue left half and the other's the red right half. An angle is in degrees
// from straight up, negative to the left.

const RADIUS = 132;
const HOLE = 53;
const TOSSUP = 0.65;
const WEDGES = [
  [0.95, 1, "Very likely", 5],
  [0.85, 0.95, "Likely", 4],
  [TOSSUP, 0.85, "Leaning", 3],
];
const MARGIN_LIMIT = 60; // points, at either end of the dial
const WOBBLE = 4; // degrees either way, at most, on the chance dial
const WOBBLE_SHARE = 1 / 8; // of the middle half of outcomes, on the margin dial
const WOBBLE_PACE = 450; // ms per step of the slowest octave of noise
const SWEEP = 500; // ms, the time constant of the move to a new reading
const GLIDE = 2500; // and of the move to a closer estimate of the same one

function shape(tag, attributes, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text != null) node.textContent = text;
  return node;
}

function point(angle, radius) {
  const radians = angle * Math.PI / 180;
  return [radius * Math.sin(radians), -radius * Math.cos(radians)].map(value => value.toFixed(2));
}

function wedge(from, to, className = "") {
  return shape("path", {
    class: className,
    d: `M${point(from, HOLE)}L${point(from, RADIUS)}A${RADIUS} ${RADIUS} 0 0 1 ${point(to, RADIUS)}`
      + `L${point(to, HOLE)}A${HOLE} ${HOLE} 0 0 0 ${point(from, HOLE)}Z`,
  });
}

function mark(angle, from, className = "") {
  const [x1, y1] = point(angle, from);
  const [x2, y2] = point(angle, RADIUS);
  return shape("line", {x1, y1, x2, y2, class: className});
}

const chanceAngle = chance => 90 - 180 * chance;
const marginAngle = margin => -90 * Math.max(-1, Math.min(1, margin / MARGIN_LIMIT));

function chanceFace() {
  const label = (angle, text, className) => {
    const [x, y] = point(angle, 93);
    return shape("text", {x, y, class: className}, text);
  };
  const face = [wedge(chanceAngle(TOSSUP), -chanceAngle(TOSSUP))];
  const labels = [label(0, "Tossup", "tossup")];
  for (const [low, high, text, shade] of WEDGES) {
    const [outer, inner] = [chanceAngle(high), chanceAngle(low)];
    const middle = (outer + inner) / 2;
    face.push(wedge(outer, inner, "left shade" + shade), wedge(-inner, -outer, "right shade" + shade));
    labels.push(label(middle, text, "left"), label(-middle, text, "right"));
  }
  return [...face, ...labels];
}

const bands = shape("g", {class: "bands"});

// Each side's part of the middle nine in ten outcomes, then of the middle half.
function shade([p5, p25, , p75, p95]) {
  return [[p5, p95], [p25, p75]].flatMap(([low, high]) => [
    wedge(marginAngle(Math.max(0, high)), marginAngle(Math.max(0, low)), "left"),
    wedge(marginAngle(Math.min(0, high)), marginAngle(Math.min(0, low)), "right"),
  ]);
}

function marginFace() {
  const face = [wedge(-90, 90), bands, mark(0, HOLE)];
  for (let margin = 5; margin < MARGIN_LIMIT; margin += 5) {
    for (const [sign, className] of [[1, "left"], [-1, "right"]]) {
      const angle = marginAngle(sign * margin);
      const labelled = margin % 10 === 0;
      face.push(mark(angle, RADIUS - (labelled ? 7 : 4), "tick"));
      if (!labelled) continue;
      const [x, y] = point(angle, RADIUS - 18);
      face.push(shape("text", {x, y, class: className, transform: `rotate(${angle} ${x} ${y})`}, "+" + margin));
    }
  }
  return face;
}

const lattice = Array.from({length: 256}, Math.random);

// Four octaves of smoothed random values, from -1 to 1.
function noise(at) {
  let sum = 0;
  for (let octave = 0, weight = 8; octave < 4; octave++, weight /= 2, at *= 2) {
    const step = Math.floor(at);
    const blend = (1 - Math.cos(Math.PI * (at - step))) / 2;
    sum += weight * (lattice[step & 255] * (1 - blend) + lattice[(step + 1) & 255] * blend);
  }
  return sum / 7.5 - 1;
}

const still = matchMedia("(prefers-reduced-motion: reduce)");

// Keeps one figure across calls to `show`, so that its needle moves on from
// where it was. `seed` is an offset into the shared noise, so that two dials do
// not wobble in step.
class Dial {
  rest = 0;
  wobble = 0;

  constructor(title, seed, face) {
    this.seed = seed;
    this.needle = shape("g", {class: "needle"});
    this.needle.append(shape("path", {d: `M-6 0L-0.8 ${-RADIUS}H0.8L6 0Z`}), shape("circle", {r: 7.5}));
    const svg = shape("svg", {viewBox: "-146 -138 292 148", "aria-hidden": "true"});
    svg.append(...face, shape("line", {x1: -140, x2: 140}), this.needle);
    this.figure = document.createElement("figure");
    this.figure.innerHTML = "<h3></h3><figcaption><b></b><small></small></figcaption>";
    this.figure.querySelector("h3").textContent = title;
    this.figure.querySelector("h3").after(svg);
  }

  // `reach` is how far the needle wobbles either way, in degrees. `reading` and
  // `unit` are each a list of nodes or text.
  show(angle, reach, reading, unit, quiet) {
    this.angle = angle;
    this.reach = reach;
    this.pace = quiet ? GLIDE : SWEEP;
    this.figure.className = "dial " + (angle < 0 ? "left" : angle > 0 ? "right" : "");
    this.figure.querySelector("b").replaceChildren(...reading);
    this.figure.querySelector("figcaption > small").replaceChildren(...unit);
    if (this.last === undefined) {
      this.last = performance.now();
      requestAnimationFrame(this.turn);
    }
    return this.figure;
  }

  turn = now => {
    const behind = still.matches ? 0 : Math.exp((this.last - now) / this.pace);
    this.rest = this.angle + (this.rest - this.angle) * behind;
    this.wobble = this.reach + (this.wobble - this.reach) * behind;
    const angle = this.rest + (still.matches ? 0 : this.wobble * noise(now / WOBBLE_PACE + this.seed));
    this.needle.setAttribute("transform", `rotate(${Math.max(-90, Math.min(90, angle)).toFixed(2)})`);
    if (this.figure.isConnected && !still.matches) {
      this.last = now;
      requestAnimationFrame(this.turn);
    } else {
      // Lets the next `show` start the loop again.
      this.last = undefined;
    }
  };
}

const chanceDial = new Dial("Chance of winning", 0, chanceFace());
const marginDial = new Dial("Projected margin", 100, marginFace());

function wobbleWithin([, p25, , p75]) {
  return WOBBLE_SHARE * 90 * (p75 - p25) / 2 / MARGIN_LIMIT;
}

// Each side's chance to a tenth of a percent. The two add up to 100, and neither
// reads as certain before it is.
export function chances({win_chance: chance}) {
  const tenths = Math.round(1000 * chance);
  if (chance > 0 && tenths === 0) return ["<0.1%", ">99.9%"];
  if (chance < 1 && tenths === 1000) return [">99.9%", "<0.1%"];
  return [tenths, 1000 - tenths].map(value => (value / 10).toFixed(1) + "%");
}

// How far the chance can be from what endless simulations would give.
function within({error}, reading) {
  const node = document.createElement("small");
  // An answer saved by an earlier version has none, and ">99.9%" is a range already.
  if (error && !reading.startsWith(">")) node.textContent = "±" + Math.max(0.1, 100 * error).toFixed(1);
  return node;
}

// The odds hold the left team's `win_chance` and, as `margins`, the 5th, 25th,
// 50th, 75th, and 95th percentiles of the points it finishes ahead by. The needle
// is at the average instead, the gap between the totals shown under the dials.
// `behind` says that plays are missing from them, and `quiet` that no play has
// moved them since they were last shown.
export function matchupDials(left, right, odds, {behind, quiet}) {
  const {win_chance: chance, margins} = odds;
  const [ours, theirs] = chances(odds);
  const margin = left.projected - right.projected;
  bands.replaceChildren(...shade(margins));
  const reading = ours === theirs ? ["Even ", within(odds, ours)]
    : chance > 0.5 ? [ours + " ", within(odds, ours), " " + left.name]
    : [theirs + " ", within(odds, theirs), " " + right.name];
  return [
    // The wobble is widest at an even chance and none at a certain one.
    chanceDial.show(chanceAngle(chance), WOBBLE * 4 * chance * (1 - chance),
      reading, ["AGM forecast", ...behind], quiet),
    marginDial.show(marginAngle(margin), wobbleWithin(margins),
      [margin === 0 ? "Even" : `${(margin > 0 ? left : right).name} +${Math.abs(margin).toFixed(2)}`],
      ["AGM forecast, in points"], quiet),
  ];
}
