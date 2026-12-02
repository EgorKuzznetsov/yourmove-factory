// Будильник фабрики YOUR MOVE (Cloudflare Worker, Cron Trigger "*/30 * * * *").
// Каждые 30 минут смотрит время в Берлине и запускает нужные задачи на GitHub.
// Фабрика сама проверяет, был ли уже ролик в этом слоте, поэтому лишние запуски безопасны.
// Секрет воркера: GH_TOKEN (fine-grained token, репозиторий yourmove-factory, Actions: Read and write).
const REPO = "EgorKuzznetsov/yourmove-factory";

function berlinNow() {
  const p = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Berlin", hour12: false, weekday: "short",
    hour: "2-digit", minute: "2-digit" }).formatToParts(new Date());
  const g = (t) => p.find((x) => x.type === t).value;
  return { day: g("weekday"), mins: parseInt(g("hour")) * 60 + parseInt(g("minute")), hour: parseInt(g("hour")) };
}

function jobs() {
  const { day, mins, hour } = berlinNow();
  const inWin = (h, m) => mins >= h * 60 + m && mins < h * 60 + m + 30;
  const list = [];
  if (inWin(11, 30) || inWin(17, 30)) list.push(["produce.yml", { mode: "scheduled" }]);
  if (day === "Sun" && inWin(14, 0)) list.push(["longform.yml", { mode: "scheduled" }]);
  if (day === "Mon" && inWin(9, 0)) list.push(["stats.yml", { mode: "scheduled" }]);
  if (hour % 3 === 0 && mins % 60 < 30) list.push(["approvals.yml", {}]);
  return list;
}

async function dispatch(env, wf, inputs) {
  const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${wf}/dispatches`, {
    method: "POST",
    headers: { Authorization: `Bearer ${env.GH_TOKEN}`, Accept: "application/vnd.github+json",
      "User-Agent": "yourmove-cron", "Content-Type": "application/json" },
    body: JSON.stringify({ ref: "main", inputs }),
  });
  return `${wf}: ${r.status}`;
}

export default {
  async scheduled(event, env, ctx) {
    for (const [wf, inputs] of jobs()) console.log(await dispatch(env, wf, inputs));
  },
  // Открой адрес воркера в браузере — увидишь время в Берлине и что бы он запустил сейчас.
  async fetch(req, env) {
    return new Response(JSON.stringify({ berlin: berlinNow(), now: jobs().map((j) => j[0]) }, null, 2),
      { headers: { "Content-Type": "application/json" } });
  },
};
