const clock = new Intl.DateTimeFormat("en-CA", {
  timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit"
});
const label = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", dateStyle: "long" });
const dateLabel = document.querySelector("#day");
const button = document.querySelector("#uncover");
const panel = document.querySelector("#solution");
let day;
let request;

function setStatus(message) {
  const line = document.createElement("p");
  line.className = "status";
  line.textContent = message;
  panel.replaceChildren(line);
}

function render(data) {
  const total = data.rounds.reduce((sum, round) => sum + round.points, 0);
  const card = document.createElement("div");
  card.className = "card";
  const summary = document.createElement("p");
  summary.className = "summary";
  const heading = document.createElement("span");
  heading.textContent = "Today’s verified answers";
  const score = document.createElement("strong");
  score.textContent = `${total} / 700 points`;
  summary.append(heading, score);
  const list = document.createElement("ol");
  for (const round of data.rounds) {
    const item = document.createElement("li");
    const body = document.createElement("div");
    const answer = document.createElement("span");
    answer.className = "answer";
    answer.textContent = round.answer;
    body.append(answer);
    if (typeof round.prompt === "string" && round.prompt.trim()) {
      const prompt = document.createElement("span");
      prompt.className = "prompt";
      prompt.textContent = round.prompt.trim();
      body.append(prompt);
    }
    const points = document.createElement("span");
    points.className = "points";
    points.textContent = `${round.points} pts`;
    item.append(body, points);
    list.append(item);
  }
  card.append(summary, list);
  panel.replaceChildren(card);
}

function syncDay() {
  const parts = Object.fromEntries(clock.formatToParts(new Date()).map(p => [p.type, p.value]));
  const current = [parts.year, parts.month, parts.day].join("-");
  if (current === day) return;
  day = current;
  request?.abort();
  dateLabel.dateTime = day;
  dateLabel.textContent = label.format(new Date(day + "T12:00:00Z"));
  panel.replaceChildren();
  panel.hidden = true;
  panel.removeAttribute("aria-busy");
  button.disabled = false;
  button.textContent = "Uncover";
  button.setAttribute("aria-expanded", "false");
}

button.addEventListener("click", async () => {
  syncDay();
  const wanted = day;
  request = new AbortController();
  const controller = request;
  const timer = setTimeout(() => controller.abort(), 15000);
  button.disabled = true;
  panel.hidden = false;
  panel.setAttribute("aria-busy", "true");
  setStatus("Loading…");
  button.setAttribute("aria-expanded", "true");
  try {
    const response = await fetch("/solutions/" + wanted + ".json", {
      cache: "no-store", signal: controller.signal
    });
    if (!response.ok) throw new Error("Unavailable");
    const data = await response.json();
    syncDay();
    if (day !== wanted) return;
    if (data.date !== wanted || !Array.isArray(data.rounds) || data.rounds.length !== 7 ||
        !data.rounds.every((r, i) => r?.round === i + 1 && typeof r.answer === "string" &&
          r.answer.trim() && Number.isFinite(r.points) && r.points >= 0 && r.points <= 100)) {
      throw new Error("Incomplete solution");
    }
    render(data);
    button.textContent = "Uncovered";
  } catch {
    syncDay();
    if (day !== wanted) return;
    setStatus("Today’s verified solution is unavailable. Try again later.");
    button.disabled = false;
  } finally {
    clearTimeout(timer);
    panel.removeAttribute("aria-busy");
  }
});

syncDay();
window.addEventListener("pageshow", syncDay);
document.addEventListener("visibilitychange", syncDay);
// Align the refresh with the next minute boundary, including New York midnight.
function tick() {
  syncDay();
  setTimeout(tick, 60000 - Date.now() % 60000);
}
tick();
