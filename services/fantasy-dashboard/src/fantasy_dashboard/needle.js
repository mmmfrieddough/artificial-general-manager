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
const ARRIVED = 0.5; // degrees from a reading that count as at it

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

// Each side's part of the middle nine in ten outcomes, then of the middle half.
function shade([p5, p25, , p75, p95]) {
  return [[p5, p95], [p25, p75]].flatMap(([low, high]) => [
    wedge(marginAngle(Math.max(0, high)), marginAngle(Math.max(0, low)), "left"),
    wedge(marginAngle(Math.min(0, high)), marginAngle(Math.min(0, low)), "right"),
  ]);
}

function marginFace() {
  const face = [wedge(-90, 90), shape("g", {class: "bands"}), mark(0, HOLE)];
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

  constructor(box, seed, face) {
    this.seed = seed;
    this.needle = shape("g", {class: "needle"});
    this.needle.append(shape("path", {d: `M-6 0L-0.8 ${-RADIUS}H0.8L6 0Z`}), shape("circle", {r: 7.5}));
    this.svg = shape("svg", {class: "dial", viewBox: "-146 -138 292 148", "aria-hidden": "true"});
    this.svg.append(...face, shape("line", {x1: -140, x2: 140}), this.needle);
    box.replaceChildren(this.svg);
  }

  // `reach` is how far the needle wobbles either way, in degrees. A `quick` move
  // goes on until it arrives, whatever is shown meanwhile.
  point(angle, reach, quick) {
    if (this.angle === undefined) this.rest = angle;
    this.angle = angle;
    this.reach = reach;
    if (quick) this.pace = SWEEP;
    else if (!this.pace || Math.abs(this.rest - angle) < ARRIVED) this.pace = GLIDE;
    this.needle.setAttribute("class", "needle " + (angle < 0 ? "left" : angle > 0 ? "right" : ""));
    if (this.last === undefined) {
      this.last = performance.now();
      requestAnimationFrame(this.turn);
    }
  }

  turn = now => {
    const behind = still.matches ? 0 : Math.exp((this.last - now) / this.pace);
    this.rest = this.angle + (this.rest - this.angle) * behind;
    this.wobble = this.reach + (this.wobble - this.reach) * behind;
    const angle = this.rest + (still.matches ? 0 : this.wobble * noise(now / WOBBLE_PACE + this.seed));
    this.needle.setAttribute("transform", `rotate(${Math.max(-90, Math.min(90, angle)).toFixed(2)})`);
    if (this.svg.isConnected && !still.matches) {
      this.last = now;
      requestAnimationFrame(this.turn);
    } else {
      // Lets the next `show` start the loop again.
      this.last = undefined;
    }
  };
}

// The chance that the left team wins.
export class ChanceDial extends Dial {
  constructor(box, seed = 0) {
    super(box, seed, chanceFace());
  }

  show(chance, quick) {
    // The wobble is widest at an even chance and none at a certain one.
    this.point(chanceAngle(chance), WOBBLE * 4 * chance * (1 - chance), quick);
  }
}

// How many points the left team is expected to finish ahead by. `margins` are the
// 5th, 25th, 50th, 75th, and 95th percentiles of it.
export class MarginDial extends Dial {
  constructor(box) {
    super(box, 100, marginFace());
  }

  show(margin, margins, quick) {
    const [, p25, , p75] = margins;
    this.svg.querySelector(".bands").replaceChildren(...shade(margins));
    this.point(marginAngle(margin), WOBBLE_SHARE * 90 * (p75 - p25) / 2 / MARGIN_LIMIT, quick);
  }
}

// The margin dial on a straight line: parts of its width, as [side, from, to] in
// percent with the left team's end first, and where the needle stands.
export function flattened(margin, [p5, p25, , p75, p95]) {
  const at = value => 50 - 50 * Math.max(-1, Math.min(1, value / MARGIN_LIMIT));
  const parts = [[p5, p95], [p25, p75]].flatMap(([low, high]) => [
    ["left", at(Math.max(0, high)), at(Math.max(0, low))],
    ["right", at(Math.min(0, high)), at(Math.min(0, low))],
  ]);
  return {parts: parts.filter(([, from, to]) => to > from), needle: at(margin)};
}
