// Dials in the style of the New York Times' 2016 election needle. The owner's
// side is the blue left half and the opponent's the red right half. An angle is
// in degrees from straight up, negative to the left.

const RADIUS = 132;
const HOLE = 53;
const WEDGES = [
  [0.95, 1, "Very likely", 5],
  [0.85, 0.95, "Likely", 4],
  [0.65, 0.85, "Leaning", 3],
];
const MARGIN_LIMIT = 60;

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

function wedge(from, to, className) {
  return shape("path", {
    class: className,
    d: `M${point(from, HOLE)}L${point(from, RADIUS)}A${RADIUS} ${RADIUS} 0 0 1 ${point(to, RADIUS)}`
      + `L${point(to, HOLE)}A${HOLE} ${HOLE} 0 0 0 ${point(from, HOLE)}Z`,
  });
}

function spoke(angle, from, to, className) {
  const [x1, y1] = point(angle, from);
  const [x2, y2] = point(angle, to);
  return shape("line", {x1, y1, x2, y2, class: className});
}

const chanceAngle = chance => 90 - 180 * chance;
const marginAngle = margin => -90 * Math.max(-1, Math.min(1, margin / MARGIN_LIMIT));

function chanceFace() {
  const face = [wedge(chanceAngle(0.65), chanceAngle(0.35), "tossup")];
  const label = (angle, text, className) => {
    const [x, y] = point(angle, 93);
    return shape("text", {x, y, class: className}, text);
  };
  const labels = [label(0, "Tossup", "tossup")];
  for (const [low, high, text, shade] of WEDGES) {
    const [outer, inner] = [chanceAngle(high), chanceAngle(low)];
    const middle = (outer + inner) / 2;
    face.push(wedge(outer, inner, "mine shade" + shade), wedge(-inner, -outer, "theirs shade" + shade));
    labels.push(label(middle, text, "mine"), label(-middle, text, "theirs"));
  }
  return [...face, ...labels];
}

function marginFace() {
  const face = [wedge(-90, 90, "blank"), spoke(0, HOLE, RADIUS, "zero")];
  for (let margin = 5; margin < MARGIN_LIMIT; margin += 5) {
    for (const [sign, className] of [[1, "mine"], [-1, "theirs"]]) {
      const angle = marginAngle(sign * margin);
      const labelled = margin % 10 === 0;
      face.push(spoke(angle, RADIUS - (labelled ? 7 : 4), RADIUS, "tick"));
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

const WOBBLE = 14;
const WOBBLE_PACE = 450;
const SWEEP = 500;
const still = matchMedia("(prefers-reduced-motion: reduce)");
// How each dial's needle stands, kept when the page redraws so that it moves on
// from there.
const poses = new Map();
let needles = [];
let last;

function turn({node, pose, target, wobble}, now, elapsed) {
  const behind = still.matches ? 0 : Math.exp(-elapsed / SWEEP);
  pose.rest = target + (pose.rest - target) * behind;
  pose.wobble = wobble + (pose.wobble - wobble) * behind;
  const angle = pose.rest + (still.matches ? 0 : pose.wobble * noise(now / WOBBLE_PACE + pose.seed));
  node.setAttribute("transform", `rotate(${Math.max(-90, Math.min(90, angle)).toFixed(2)})`);
}

function animate(now) {
  needles = needles.filter(needle => needle.node.isConnected);
  for (const needle of needles) turn(needle, now, now - last);
  last = now;
  if (needles.length) requestAnimationFrame(animate);
}

// `open` is how undecided the matchup is, from 0 to 1, and sets how far the
// needle wobbles.
function dial(title, face, {target, open, leader, reading, unit}) {
  const figure = document.createElement("figure");
  figure.className = "dial " + leader;
  const svg = shape("svg", {viewBox: "-146 -138 292 148", "aria-hidden": "true"});
  const node = shape("g", {class: "needle"});
  node.append(shape("path", {d: `M-6 0L-0.8 ${-RADIUS}H0.8L6 0Z`}), shape("circle", {r: 7.5}));
  svg.append(...face, shape("line", {x1: -140, x2: 140, class: "base"}), node);

  const caption = document.createElement("figcaption");
  for (const [tag, text] of [["b", reading], ["small", unit]]) {
    const line = document.createElement(tag);
    line.textContent = text;
    caption.append(line);
  }
  const heading = document.createElement("h3");
  heading.textContent = title;
  figure.append(heading, svg, caption);

  if (!needles.length) {
    last = performance.now();
    requestAnimationFrame(animate);
  }
  if (!poses.has(title)) poses.set(title, {rest: 0, wobble: 0, seed: poses.size * 100});
  needles.push({node, pose: poses.get(title), target, wobble: WOBBLE * open});
  return figure;
}

function leading(lead, mine, other) {
  if (lead === 0) return ["even", ""];
  return lead > 0 ? ["mine", mine.name] : ["theirs", other.name];
}

export function chanceDial(mine, other) {
  const chance = mine.win_chance;
  const [leader, name] = leading(chance - 0.5, mine, other);
  const percent = Math.round(100 * Math.max(chance, 1 - chance));
  return dial("Chance of winning", chanceFace(), {
    target: chanceAngle(chance), leader,
    open: 4 * chance * (1 - chance),
    reading: name ? `${percent}% ${name}` : "Even",
    unit: "ESPN forecast",
  });
}

export function marginDial(mine, other) {
  const margin = mine.projected - other.projected;
  const [leader, name] = leading(margin, mine, other);
  const projected = mine.projected + other.projected;
  const left = projected ? 1 - (mine.points + other.points) / projected : 0;
  return dial("Projected margin", marginFace(), {
    target: marginAngle(margin), leader,
    open: Math.sqrt(Math.max(0, left)),
    reading: name ? `${name} +${Math.abs(margin).toFixed(2)}` : "Even",
    unit: "ESPN forecast, in points",
  });
}
