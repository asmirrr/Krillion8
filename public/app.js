const clock = new Intl.DateTimeFormat("en-CA", {
  timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit"
});
const label = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", dateStyle: "long" });
const dateLabel = document.querySelector("#day");
const button = document.querySelector("#uncover");
const panel = document.querySelector("#solution");
let day;
let request;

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
  button.disabled = false;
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
  panel.textContent = "Loading…";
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
        !data.rounds.every((r, i) => r?.round === i + 1 && typeof r.answer === "string" && r.answer.trim())) {
      throw new Error("Incomplete solution");
    }
    const list = document.createElement("ol");
    for (const {answer} of data.rounds) {
      const item = document.createElement("li");
      item.textContent = answer;
      list.append(item);
    }
    panel.replaceChildren(list);
  } catch {
    syncDay();
    if (day !== wanted) return;
    panel.textContent = "Today’s verified solution is unavailable. Try again later.";
    button.disabled = false;
  } finally {
    clearTimeout(timer);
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
