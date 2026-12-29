// Cloudflare starts `scheduled` every minute while the market is open. `fetch` shows the results page.
import { look, newAccount, newYork, value } from "./strategy.js";
import page from "./page.html";

const START_MONEY = 100_000;
const LISTS = "https://raw.githubusercontent.com/dominiquedes/momentum-backtest/paper-results/state.json";
const YAHOO = "https://query1.finance.yahoo.com/v8/finance/";

function yahooMarket() {
  let requests = 0;
  const get = async (url, again = true) => {
    requests++;
    try { return await getOnce(url); }
    catch (problem) { if (!again) throw problem; return get(url, false); }      // tries a second time
  };
  const getOnce = async url => {
    const reply = await fetch(url, { headers: { "User-Agent": "Mozilla/5.0" }, signal: AbortSignal.timeout(8_000) });
    if (!reply.ok) { await reply.body?.cancel(); throw new Error(`${new URL(url).hostname} answered ${reply.status}`); }
    return reply.json();
  };
  const chart = async (symbol, dates, interval) => {
    const { timestamp: times = [], indicators } =
      (await get(`${YAHOO}chart/${symbol}?${dates}&interval=${interval}`)).chart.result[0];
    const q = indicators.quote[0], adjusted = indicators.adjclose?.[0].adjclose;
    return times.map((time, i) => ({ time, high: q.high?.[i], low: q.low?.[i], close: q.close?.[i], adjusted: adjusted?.[i] }))
      .filter(b => b.close != null && b.high != null && b.low != null);
  };
  return {
    requests: () => requests,
    async prices(symbols) {
      const groups = [];
      for (let i = 0; i < symbols.length; i += 20) groups.push(symbols.slice(i, i + 20));
      const replies = await Promise.all(groups.map(g => get(`${YAHOO}spark?symbols=${g.join(",")}&range=1d&interval=1d`)));
      return Object.fromEntries(Object.entries(Object.assign({}, ...replies)).filter(([, x]) => x?.close?.length)
        .map(([s, x]) => [s, { price: x.close.at(-1), time: x.timestamp.at(-1), previousClose: x.chartPreviousClose }]));
    },
    minutes: (symbol, from, to) => chart(symbol, `period1=${from}&period2=${to + 60}`, "1m"),
    async lastDay(symbol, today) {                      // the last full trading day before today
      const day = (await chart(symbol, "range=5d", "1d")).filter(b => newYork(b.time).date < today).at(-1);
      return { date: newYork(day.time).date, low: day.low * (day.adjusted ? day.adjusted / day.close : 1) };
    },
    async list(today) {                                 // saved by the daily bot after every close
      const day = (await get(LISTS)).days.filter(d => d.date < today).at(-1);
      return { date: day.date, stocks: day.picks };
    },
  };
}

async function everyMinute(env, seconds) {
  const saved = await env.DB.prepare("SELECT version, body FROM state WHERE id = 1").first();
  const account = saved ? JSON.parse(saved.body) : newAccount(START_MONEY), version = saved?.version ?? 0;
  if (seconds <= account.minute) return "this minute is already done";
  const { note, trades, actions, spy } = await look(account, seconds, yahooMarket());
  if (!trades) return note;
  account.minute = seconds;

  // Saved all together. If another run saved first, `run` won't match and nothing is written twice.
  const run = crypto.randomUUID(), worth = value(account), mine = "WHERE (SELECT run FROM state WHERE id = 1) = ?";
  await env.DB.batch([
    env.DB.prepare(`INSERT INTO state (id, version, run, body) VALUES (1, 1, ?1, ?2)
      ON CONFLICT (id) DO UPDATE SET version = version + 1, run = ?1, body = ?2 WHERE version = ?3`)
      .bind(run, JSON.stringify(account), version),
    env.DB.prepare(`INSERT OR REPLACE INTO minutes SELECT ?, ?, ? ${mine}`).bind(seconds, worth, spy, run),
    env.DB.prepare(`INSERT OR REPLACE INTO days SELECT ?, ?, ? ${mine}`).bind(account.day, worth, spy, run),
    ...(trades.length ? [env.DB.prepare(`INSERT INTO trades (time, action, symbol, price, why)
      SELECT ?1, x.value ->> 'action', x.value ->> 'symbol', x.value ->> 'price', x.value ->> 'why'
      FROM json_each(?2) x WHERE (SELECT run FROM state WHERE id = 1) = ?3`).bind(seconds, JSON.stringify(trades), run)] : []),
    ...(actions.length ? [env.DB.prepare(`INSERT INTO actions (time, text)
      SELECT ?1, x.value FROM json_each(?2) x WHERE (SELECT run FROM state WHERE id = 1) = ?3`).bind(seconds, JSON.stringify(actions), run)] : []),
  ]);
  return note;
}

async function results(env) {
  const saved = await env.DB.prepare("SELECT body FROM state WHERE id = 1").first();
  if (!saved) return { opened: null };
  const a = JSON.parse(saved.body);
  const [minutes, days, trades, actions] = await env.DB.batch([
    env.DB.prepare("SELECT time, value, spy FROM minutes WHERE time > ? ORDER BY time").bind(a.minute - 8 * 3600),
    env.DB.prepare("SELECT day, value, spy FROM days ORDER BY day"),
    env.DB.prepare("SELECT time, action, symbol, price, why FROM trades WHERE why <> 'already on the list' ORDER BY id DESC LIMIT 25"),
    env.DB.prepare("SELECT time, text FROM actions ORDER BY time DESC, id DESC LIMIT 40"),
  ]);
  return { start: a.start, spyStart: a.spyStart, opened: a.opened, checked: a.minute, day: a.day, done: a.done === a.day,
    listDate: a.listDate, stale: a.stale, value: value(a), owned: Object.keys(a.shares).sort(), selling: a.selling,
    waiting: Object.entries(a.waiting).map(([symbol, days]) => ({ symbol, days, step: a.told?.[symbol] ?? 0, low: a.lows[symbol] ?? null, price: a.last[symbol] ?? null })),
    minutes: minutes.results, days: days.results, trades: trades.results, actions: actions.results, tradesToday: a.tradesToday ?? 0 };
}

export default {
  async scheduled(event, env) {
    const time = Math.floor(event.scheduledTime / 1000);
    try {
      console.log(JSON.stringify({ time, note: await everyMinute(env, time) }));
    } catch (problem) {                                 // the account isn't saved, so the next minute starts clean
      console.error(JSON.stringify({ time, skipped: String(problem) }));
      await env.DB.prepare(`INSERT INTO actions (time, text) SELECT ?1, ?2
        WHERE NOT EXISTS (SELECT 1 FROM actions WHERE time > ?1 - 1800 AND text = ?2)`)   // at most twice an hour
        .bind(time, "Skipped a check because some prices didn’t load.").run().catch(() => {});
      throw problem;
    }
  },
  async fetch(request, env) {
    const { pathname } = new URL(request.url);
    if (request.method !== "GET" && request.method !== "HEAD") return new Response("Not allowed", { status: 405 });
    if (pathname === "/data") return Response.json(await results(env), { headers: { "Cache-Control": "public, max-age=15" } });
    if (pathname !== "/") return new Response("Not found", { status: 404 });
    return new Response(page, { headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "public, max-age=300" } });
  },
};
