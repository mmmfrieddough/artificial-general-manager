// The chance of winning as a line over time, with the plays that moved it. It can be
// zoomed by pinching, by dragging across it with a mouse, or with Ctrl or Cmd and the
// wheel, and moved by dragging it with a finger or by the small copy of it below.

const AXIS = 46; // px at the right, for the chances
const FOOT = 20; // px at the bottom, for the times
const NARROWEST = 120; // seconds
const WHOLE = 0.98; // of all there is, from which a stretch counts as all of it
const STEPS = [60, 120, 300, 600, 900, 1800, 3600, 7200, 14400, 43200, 86400];
const NUMBERED = 0.005; // the smallest effect to get a number on the graph
const GLIDE = 260; // ms

const still = matchMedia("(prefers-reduced-motion: reduce)");
export const escaped = text => String(text).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const fixed = value => value.toFixed(1);
const clock = at => new Date(1000 * at).toLocaleTimeString(undefined, {hour: "numeric", minute: "2-digit"}).replace(/\s*[AP]M$/i, "");
export const weekday = at => new Date(1000 * at).toLocaleDateString(undefined, {weekday: "short"});

// The index of the last point at or before a time, or 0.
export function before(points, at) {
  let low = 0, high = points.length - 1;
  while (low < high) {
    const middle = (low + high + 1) >> 1;
    if (points[middle][0] <= at) low = middle;
    else high = middle - 1;
  }
  return low;
}

const path = (points, x, y) => points.map(([at, chance], n) => `${n ? "L" : "M"}${fixed(x(at))} ${fixed(y(chance))}`).join("");

// The space between the line and even, in the color of the side it is on.
function areas(points, x, y, even, key, width, height) {
  if (!points.length) return "";
  const outline = `${path(points, x, y)}L${fixed(x(points.at(-1)[0]))} ${even}L${fixed(x(points[0][0]))} ${even}Z`;
  return `<clipPath id="${key}-left"><rect width="${width}" height="${Math.max(0, even)}"/></clipPath>`
    + `<clipPath id="${key}-right"><rect y="${even}" width="${width}" height="${Math.max(0, height - even)}"/></clipPath>`
    + `<path class="area left" d="${outline}" clip-path="url(#${key}-left)"/>`
    + `<path class="area right" d="${outline}" clip-path="url(#${key}-right)"/>`;
}

// A small one with nothing to read or touch.
export function spark(svg, points, [from, to], key) {
  const {clientWidth: width, clientHeight: height} = svg;
  if (!width) return;
  const x = at => width * (at - from) / (to - from);
  const y = chance => height * (1 - chance);
  const seen = points.slice(before(points, from)).filter(([at]) => at <= to);
  svg.innerHTML = `<line class="grid even" x1="0" x2="${width}" y1="${height / 2}" y2="${height / 2}"/>`
    + areas(seen, x, y, height / 2, key, width, height) + `<path class="trace" d="${path(seen, x, y)}"/>`;
}

// Keeps the boxes that words and dots take up, so that none cover each other.
class Room {
  taken = [];

  constructor(line) {
    this.line = line;
  }

  take(box) {
    this.taken.push(box);
  }

  free([left, top, right, bottom]) {
    return !this.taken.some(t => left < t[2] && right > t[0] && top < t[3] && bottom > t[1]);
  }

  offLine([left, top, right, bottom]) {
    return !this.line.some(([x, y], n) => {
      const [x2, y2] = this.line[n + 1] ?? [x, y];
      return x2 > left && x < right && Math.max(y, y2) > top && Math.min(y, y2) < bottom;
    });
  }
}

export class Graph {
  // The stretch on show. One that follows keeps its right edge at the newest moment.
  from = 0;
  to = 0;
  low = 0;
  high = 1;
  width = Infinity;
  end = 0;
  follows = true;
  marks = [];
  told = null;

  // `tell` gives what to say of a moment, and of a play where there is one. `pick`
  // is called with a play that was touched, and `looked` once the stretch has changed.
  constructor({plot, map, tip}, {tell, pick, looked}) {
    Object.assign(this, {plot, map, tip, tell, pick, looked});
    this.listen();
    new ResizeObserver(() => this.data && this.draw()).observe(plot);
  }

  // `points` are [time, the left team's chance], and `extent` all the time there is to
  // see. Each play has an `at`, a `chance` after it, and the `effect` on the left team,
  // `clear` where it can be told from none.
  show(data) {
    this.data = data;
    if (!this.gliding) Object.assign(this, this.aim());
    this.draw();
  }

  // Goes back to all there is, at the next `show`.
  reset() {
    this.width = Infinity;
    this.follows = true;
  }

  get zoomed() {
    const [start, stop] = this.data.extent;
    return this.width < WHOLE * (stop - start);
  }

  aim() {
    const {points, extent: [start, stop]} = this.data;
    const width = Math.min(stop - start, this.width);
    const to = this.follows ? stop : Math.max(start + width, Math.min(stop, this.end));
    const from = to - width;
    if (!this.zoomed) return {from: start, to: stop, low: 0, high: 1};
    const seen = points.slice(before(points, from)).filter(([at]) => at <= to).map(([, chance]) => chance);
    if (!seen.length) return {from, to, low: 0, high: 1};
    let low = Math.min(...seen), high = Math.max(...seen);
    const spare = Math.max(0.02, 0.15 * (high - low));
    low -= spare;
    high += spare;
    if (high - low < 0.14) {
      const middle = (low + high) / 2;
      low = middle - 0.07;
      high = middle + 0.07;
    }
    if (low < 0) high -= low;
    if (high > 1) low -= high - 1;
    return {from, to, low: Math.max(0, low), high: Math.min(1, high)};
  }

  // Shows the last `width` seconds up to `end`, or up to the newest moment.
  look(width, end, smooth) {
    const [start, stop] = this.data.extent;
    this.width = width >= WHOLE * (stop - start) ? Infinity : Math.max(NARROWEST, width);
    this.follows = end === undefined || end >= stop - 1;
    this.end = Math.min(stop, end ?? stop);
    cancelAnimationFrame(this.gliding);
    this.gliding = undefined;
    const was = {from: this.from, to: this.to, low: this.low, high: this.high};
    const aim = this.aim();
    if (!smooth || still.matches || !was.to) {
      Object.assign(this, aim);
      this.draw();
      return this.looked();
    }
    const began = performance.now();
    const glide = now => {
      const gone = Math.min(1, (now - began) / GLIDE);
      const eased = 1 - (1 - gone) ** 3;
      for (const key in aim) this[key] = was[key] + (aim[key] - was[key]) * eased;
      this.draw();
      this.gliding = gone < 1 ? requestAnimationFrame(glide) : undefined;
      if (gone === 1) this.looked();
    };
    this.gliding = requestAnimationFrame(glide);
  }

  // The time at a place across the plot.
  at(px) {
    return this.from + (this.to - this.from) * Math.max(0, Math.min(this.across, px)) / this.across;
  }

  draw() {
    const {plot, from, to, low, high} = this;
    const {points, names: [left, right], picked} = this.data;
    const width = plot.clientWidth, height = plot.clientHeight;
    if (!width || to <= from) return;
    const across = this.across = width - AXIS, tall = this.tall = height - FOOT;
    const x = at => across * (at - from) / (to - from);
    const y = this.y = chance => 6 + (tall - 12) * (high - chance) / (high - low);
    // One point past each edge, so that the line runs up to it.
    const first = before(points, from), last = Math.min(points.length, before(points, to) + 2);
    const near = points.slice(first, last);
    const whole = high - low > 0.99;
    const even = Math.max(0, Math.min(tall, y(0.5)));
    const room = new Room(near.map(([at, chance]) => [x(at), y(chance)]));
    const title = (name, side, base) => {
      // Estimated, since text has no size until it is drawn.
      const wide = 6.9 * name.length;
      const box = start => [start, base - 13, start + wide, base + 4];
      const start = [2, (across - wide) / 2, across - wide - 2].find(one => room.offLine(box(one))) ?? 2;
      room.take(box(start));
      return `<text class="side ${side}" x="${fixed(start)}" y="${base}">${escaped(name)}</text>`;
    };
    const titles = (whole || high > 0.52 ? title(left, "left", 20) : "")
      + (whole || low < 0.48 ? title(right, "right", tall - 11) : "");
    const labels = this.place(x, y, room);
    const newest = points.at(-1);
    plot.innerHTML = `<clipPath id="plot-inside"><rect width="${across}" height="${tall + 4}"/></clipPath>`
      + this.scale(whole) + this.times(x, height)
      + `<g clip-path="url(#plot-inside)">${areas(near, x, y, even, "plot", across, tall + 4)}<path class="trace" d="${path(near, x, y)}"/></g>`
      + this.marks.map(({px, play}) => `<circle class="dot ${!play.clear ? "unclear" : play.effect > 0 ? "left" : "right"}${play.id === picked ? " picked" : ""}" cx="${fixed(px)}" cy="${fixed(y(play.chance))}" r="${fixed(3.4 + Math.min(4, 55 * Math.abs(play.effect)))}"/>`).join("")
      + labels
      + (newest[0] >= from && newest[0] <= to ? `<circle class="newest" cx="${fixed(x(newest[0]))}" cy="${fixed(y(newest[1]))}" r="4"/>` : "")
      + titles + `<line class="cursor" y1="0" y2="${tall}"/><rect class="pull" height="${tall}"/>`;
    this.drawMap();
    if (this.told !== null) this.read(this.told);
  }

  scale(whole) {
    const {low, high, y, across} = this;
    const chances = whole ? [100, 75, 50, 25, 0] : Array.from({length: 21}, (_, n) => 5 * n).filter(one =>
      one > 100 * low + 0.6 && one < 100 * high - 0.6 && (high - low < 0.45 || one % 10 === 0));
    return chances.map(one => {
      const at = fixed(y(one / 100)), side = one > 50 ? "left" : "right";
      return `<line class="grid${one === 50 ? " even" : ""}" x1="0" x2="${across}" y1="${at}" y2="${at}"/>`
        + (one === 50 ? `<text x="${across + 8}" y="${+at + 4}">Even</text>`
          : `<text class="side ${side}" x="${across + 8}" y="${+at + 4}">${Math.max(one, 100 - one)}%</text>`);
    }).join("");
  }

  times(x, height) {
    const {from, to, across} = this;
    const step = STEPS.find(one => across * one / (to - from) > 62) ?? STEPS.at(-1);
    const zone = 60 * new Date(1000 * from).getTimezoneOffset();
    let words = "";
    for (let at = Math.ceil((from - zone) / step) * step + zone; at <= to; at += step) {
      const px = x(at);
      if (px > across - 14) break;
      words += `<text class="${px < 18 ? "" : "middle"}" x="${fixed(px)}" y="${height - 3}">${step >= 43200 ? weekday(at) : clock(at)}</text>`;
    }
    return words;
  }

  // The biggest plays take their places first, dot and number together, so that
  // zooming in brings out more of them.
  place(x, y, room) {
    const {from, to, across, tall} = this;
    const {plays, picked} = this.data;
    const wanted = plays.filter(play => play.at >= from && play.at <= to)
      .sort((a, b) => (b.id === picked) - (a.id === picked) || Math.abs(b.effect) - Math.abs(a.effect));
    const words = [];
    this.marks = [];
    for (const play of wanted) {
      const px = x(play.at), middle = y(play.chance);
      const dot = [px - 4, middle - 4, px + 4, middle + 4];
      if (this.marks.some(mark => Math.abs(mark.px - px) < 8) || !room.free(dot)) continue;
      this.marks.push({px, play});
      room.take(dot);
      if (!play.clear || Math.abs(play.effect) < NUMBERED) continue;
      const number = "+" + fixed(100 * Math.abs(play.effect)), half = 4 * number.length;
      const above = [0, middle - 25], below = [0, middle + 10];
      const beside = [[half + 9, middle - 8], [-half - 9, middle - 8]];
      for (const [over, top] of play.effect > 0 ? [above, below, ...beside] : [below, above, ...beside]) {
        const box = [px + over - half, top, px + over + half, top + 15];
        if (box[0] < 0 || box[2] > across || top < 2 || box[3] > tall - 2) continue;
        if (!room.free(box) || !room.offLine(box)) continue;
        room.take([box[0] - 3, box[1], box[2] + 3, box[3]]);
        words.push(`<text class="side number middle ${play.effect > 0 ? "left" : "right"}" x="${fixed(px + over)}" y="${fixed(top + 12)}">${number}</text>`);
        break;
      }
    }
    return words.join("");
  }

  drawMap() {
    this.map.classList.toggle("shown", this.zoomed);
    if (!this.zoomed) return;
    const {points, extent: [start, stop]} = this.data;
    const x = at => this.across * (at - start) / (stop - start);
    const seen = points.slice(before(points, start)).filter(([at]) => at <= stop);
    const left = fixed(x(this.from)), wide = fixed(Math.max(6, x(this.to) - x(this.from)));
    this.map.innerHTML = `<path class="trace" d="${path(seen, x, chance => 2 + 26 * (1 - chance))}"/>`
      + `<rect class="window" x="${left}" y=".75" width="${wide}" height="28.5" rx="4"/>`;
  }

  // Says what the line was at a place across the plot, or stops saying it. Returns
  // the play there.
  read(px) {
    const cursor = this.plot.querySelector(".cursor");
    this.told = px === null || px > this.across + 10 ? null : px;
    this.tip.classList.toggle("shown", this.told !== null);
    cursor?.classList.toggle("shown", this.told !== null);
    if (this.told === null) return;
    const mark = this.marks.filter(one => Math.abs(one.px - px) < 14)
      .sort((a, b) => Math.abs(a.px - px) - Math.abs(b.px - px))[0];
    const at = mark ? mark.play.at : this.at(px);
    const {points} = this.data;
    const chance = mark ? mark.play.chance : points[before(points, at)][1];
    const x = mark ? mark.px : Math.max(0, Math.min(this.across, px)), y = this.y(chance);
    this.tip.innerHTML = this.tell(at, chance, mark?.play);
    const {offsetWidth: wide, offsetHeight: high} = this.tip;
    this.tip.style.left = Math.max(0, Math.min(x - wide / 2, this.across + AXIS - wide)) + "px";
    this.tip.style.top = (y > this.tall / 2 ? Math.max(-6, y - high - 16) : y + 16) + "px";
    cursor?.setAttribute("x1", x);
    cursor?.setAttribute("x2", x);
    return mark?.play;
  }

  // Keeps the time under the pointer where it is.
  zoom(factor, px) {
    const at = this.at(px), width = (this.to - this.from) * factor;
    this.look(width, at + (this.to - at) * factor);
  }

  listen() {
    const {plot, map} = this;
    const held = new Map();
    let pinch, pulled, drag, hold, slid = false;
    const across = event => event.clientX - plot.getBoundingClientRect().left;
    const hover = event => event.pointerType === "mouse";

    plot.addEventListener("pointerdown", event => {
      const px = across(event);
      held.set(event.pointerId, px);
      clearTimeout(hold);
      plot.setPointerCapture(event.pointerId);
      if (hover(event)) {
        pulled = px;
      } else if (held.size === 2) {
        this.read(null);
        drag = undefined;
        const [a, b] = [...held.values()];
        pinch = {gap: Math.abs(a - b), at: this.at((a + b) / 2), width: this.to - this.from};
      } else if (!this.zoomed) {
        this.read(px);
      } else {
        // A finger moves a zoomed graph, and one held still reads it.
        drag = {px, to: this.to, moved: false};
        hold = setTimeout(() => {
          if (!drag || drag.moved) return;
          drag = undefined;
          this.read(held.get(event.pointerId));
        }, 300);
      }
    });

    plot.addEventListener("pointermove", event => {
      const px = across(event);
      if (held.has(event.pointerId)) held.set(event.pointerId, px);
      if (pinch && held.size === 2) {
        const [a, b] = [...held.values()];
        const width = pinch.width * pinch.gap / Math.max(20, Math.abs(a - b));
        this.look(width, pinch.at + Math.max(NARROWEST, width) * (1 - (a + b) / 2 / this.across));
      } else if (drag) {
        const by = px - drag.px;
        if (Math.abs(by) > 6) drag.moved = true;
        if (!drag.moved) return;
        this.read(null);
        this.slide(drag.to - by / this.across * (this.to - this.from));
      } else if (pulled !== undefined && Math.abs(px - pulled) > 6) {
        this.read(null);
        const [a, b] = [pulled, Math.max(0, Math.min(this.across, px))].sort((p, q) => p - q);
        const pull = plot.querySelector(".pull");
        pull.setAttribute("x", a);
        pull.setAttribute("width", b - a);
        pull.classList.add("shown");
      } else {
        this.read(px);
      }
    });

    const release = event => {
      const from = pulled, px = Math.min(this.across, across(event));
      if (drag?.moved || pinch) slid = true;
      const moved = slid;
      held.delete(event.pointerId);
      pulled = drag = undefined;
      clearTimeout(hold);
      if (held.size < 2) pinch = undefined;
      // The last finger of a pinch to leave has not touched a play.
      if (!held.size) slid = false;
      if (moved || held.size) return;
      if (event.type === "pointerup") {
        if (from !== undefined && Math.abs(px - from) > 8) {
          const [a, b] = [this.at(from), this.at(px)].sort((p, q) => p - q);
          return this.look(b - a, b, true);
        }
        const play = this.read(px);
        if (play) this.pick(play);
      }
      if (!hover(event)) setTimeout(() => held.size || this.read(null), 2500);
    };
    plot.addEventListener("pointerup", release);
    plot.addEventListener("pointercancel", release);
    plot.addEventListener("pointerleave", event => {
      if (hover(event) && !held.size) this.read(null);
    });
    plot.addEventListener("dblclick", () => this.look(Infinity, undefined, true));
    plot.addEventListener("wheel", event => {
      if (event.ctrlKey || event.metaKey) {
        event.preventDefault();
        this.zoom(Math.exp(event.deltaY / 120), across(event));
      } else if (this.zoomed && Math.abs(event.deltaX) > Math.abs(event.deltaY)) {
        event.preventDefault();
        this.slide(this.to + event.deltaX / this.across * (this.to - this.from));
      }
    }, {passive: false});
    plot.addEventListener("keydown", event => {
      if (event.key === "+" || event.key === "=") this.zoom(0.5, this.across / 2);
      else if (event.key === "-") this.zoom(2, this.across / 2);
      else if (event.key === "0") this.look(Infinity, undefined, true);
      else if (event.key === "ArrowLeft" || event.key === "ArrowRight") this.step(event.key === "ArrowLeft" ? -1 : 1);
      else return;
      event.preventDefault();
    });

    let grip;
    const mapped = event => {
      const [start, stop] = this.data.extent;
      return start + (stop - start) * (event.clientX - map.getBoundingClientRect().left) / this.across;
    };
    map.addEventListener("pointerdown", event => {
      const at = mapped(event);
      grip = at >= this.from && at <= this.to ? this.to - at : (this.to - this.from) / 2;
      map.setPointerCapture(event.pointerId);
      this.slide(at + grip);
    });
    map.addEventListener("pointermove", event => {
      if (map.hasPointerCapture(event.pointerId)) this.slide(mapped(event) + grip);
    });
  }

  // Moves the same width to end at a time.
  slide(end) {
    const width = this.to - this.from;
    this.look(width, Math.max(this.data.extent[0] + width, end));
  }

  // Goes to the next marked play, one way or the other.
  step(by) {
    const line = [...this.marks].sort((a, b) => a.px - b.px);
    if (!line.length) return;
    const now = line.findIndex(({play}) => play.id === this.data.picked);
    const next = line[now < 0 ? line.length - 1 : Math.max(0, Math.min(line.length - 1, now + by))];
    this.pick(next.play);
    this.read(next.px);
  }
}
