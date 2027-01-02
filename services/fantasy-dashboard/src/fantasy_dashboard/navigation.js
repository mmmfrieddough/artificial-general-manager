import {ask} from "/connection.js";
import {destination, changeWeek, parseTarget} from "/routes.mjs";

const page = location.pathname.slice(1) || "matchup";
const target = parseTarget(page, location.search);
export const requested = target ?? {};
const bar = document.querySelector("#navigation");
let chosen = requested, schedule;

bar.innerHTML = '<a href="/matchup">Matchups</a><a href="/season">Season</a><div hidden><button aria-label="Previous week">‹</button><select aria-label="Choose week"></select><button aria-label="Next week">›</button><button>Now</button></div>';
const [matchups, season] = bar.querySelectorAll("a");
const [previous, next, now] = bar.querySelectorAll("button");
const select = bar.querySelector("select");
bar.querySelector(`[href="/${page}"]`)?.setAttribute("aria-current", "page");
const go = week => location.assign(destination("matchup", changeWeek(chosen, week)));
previous.onclick = () => go(select.options[select.selectedIndex - 1].value);
next.onclick = () => go(select.options[select.selectedIndex + 1].value);
now.onclick = () => go();
select.onchange = () => go(select.value);

export function notice(message) {
  const node = document.getElementById("notice");
  node.textContent = message;
  node.hidden = !message;
}
if (!target) {
  history.replaceState(null, "", location.pathname);
  notice("Invalid dashboard link. Showing the default view.");
}

export function navigate(state, action) {
  chosen = state;
  matchups.href = destination("matchup", state);
  season.href = destination("season", state);
  const link = document.querySelector("footer a");
  if (link) link.href = season.href;
  if (action) {
    const path = destination(page, state);
    if (path && path !== location.pathname + location.search) history[action](null, "", path);
  }
  if (!schedule?.weeks?.length) return;
  select.value = state.week ?? schedule.current;
  previous.disabled = select.selectedIndex <= 0;
  next.disabled = select.selectedIndex < 0 || select.selectedIndex === select.length - 1;
  now.hidden = Number(select.value) === schedule.current;
  select.parentElement.hidden = false;
}

export async function weeks() {
  schedule = await (await ask("/matchup/history", AbortSignal.timeout(10000))).json();
  select.replaceChildren(...(schedule.weeks ?? []).map(({week, scheduled}) =>
    new Option("Week " + week + (scheduled ? "" : " · TBD"), week)));
  navigate(chosen);
  return schedule;
}

navigate(chosen);
window.addEventListener("popstate", () => location.reload());
