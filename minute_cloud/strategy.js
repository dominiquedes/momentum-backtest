// The rules of minute_bot.py, written in JavaScript so Cloudflare can run them every minute.
// Fake money only. Nothing here can reach a broker.

export const COST = 0.001;        // 0.10% of every dollar bought or sold
export const NEAR = 0.002;        // a retest comes within 0.2% of yesterday's low
export const LIFT = 0.01;         // after being at least 1% above it
export const STOP = 0.01;         // a close 1% below it cancels the retest for that day
export const WAIT_DAYS = 10;
const MAX_REQUESTS = 44;          // the free plan allows 50 per run

// ---------- The rules ----------

/** Adds one finished bar to what the bot has seen today. True when it confirms a retest of yesterday's low. */
export function followDip(seen, bar, oldLow) {
  if (seen.over) return false;
  if (seen.lifted) {                                  // it rose 1% above the low in an earlier minute
    if (bar.close <= oldLow * (1 - STOP)) { seen.over = true; return false; }
    if (bar.low <= oldLow * (1 + NEAR)) seen.touched = true;
    if (seen.touched && bar.close > oldLow) return seen.over = true;
  }
  if (bar.high >= oldLow * (1 + LIFT)) seen.lifted = true;
  return false;
}

export function newAccount(money) {
  return { start: money, cash: money, shares: {}, waiting: {}, last: {}, selling: [], lows: {}, seen: {}, told: {}, tradesToday: 0,
           day: null, done: null, listDate: null, stale: false, opened: null, spyStart: null, minute: 0 };
}

export function value(account) {
  let total = account.cash;
  for (const [s, n] of Object.entries(account.shares)) total += n * account.last[s];
  return total;
}

/** Own exactly these stocks, in equal amounts. Costs are paid on everything bought or sold. */
export function changeTo(account, wanted, why) {
  const stocks = [...new Set(wanted)].filter(s => account.last[s] > 0).sort();
  const before = {};
  for (const [s, n] of Object.entries(account.shares)) before[s] = n * account.last[s];
  let total = value(account), traded = 0;
  const each = stocks.length ? total / stocks.length : 0, keep = new Set(stocks), trades = [];
  for (const s of [...new Set([...stocks, ...Object.keys(before)])].sort()) {
    traded += Math.abs((keep.has(s) ? each : 0) - (before[s] ?? 0));
    if (keep.has(s) !== s in before)
      trades.push({ action: keep.has(s) ? "buy" : "sell", symbol: s, price: account.last[s], why: why[s] ?? "" });
  }
  total -= traded * COST;
  account.shares = Object.fromEntries(stocks.map(s => [s, total / stocks.length / account.last[s]]));
  account.cash = stocks.length ? 0 : total;
  return trades;
}

export function startDay(account, list) {
  account.waiting = Object.fromEntries(list.filter(s => !(s in account.shares)).map(s => [s, account.waiting[s] ?? 0]));
  account.selling = Object.keys(account.shares).filter(s => !list.includes(s));
}

export function endDay(account, prices) {
  for (const s in account.waiting) account.waiting[s] += 1;
  const late = Object.keys(account.waiting).filter(s => account.waiting[s] >= WAIT_DAYS && prices[s] > 0);
  if (!late.length && !account.selling.length) return [];
  const why = {};
  for (const s of account.selling) why[s] = "left the list";
  for (const s of late) { why[s] = `day ${WAIT_DAYS}, no retest`; delete account.waiting[s]; }
  const keep = Object.keys(account.shares).filter(s => !account.selling.includes(s));
  const trades = changeTo(account, [...keep, ...late], why);
  account.selling = [];
  return trades;
}

/** After a 4-for-1 split there are 4 times the shares at a quarter of the price. */
export function splitRatio(savedClose, yahooClose) {
  const ratio = savedClose / yahooClose;
  if (!(ratio > 0) || (ratio > 0.8 && ratio < 1.24)) return 1;
  for (let below = 1; below <= 4; below++) {
    const above = Math.round(ratio * below);
    if (above && Math.abs(ratio / (above / below) - 1) < 0.03) return above / below;
  }
  for (let below = 5; below <= 100; below++)            // reverse splits, such as 1 for 10
    if (Math.abs(ratio * below - 1) < 0.03) return 1 / below;
  return 1;
}

// ---------- Telling people what it does ----------

const { format: money } = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const names = list => list.length ? list.join(", ") : "none";
const niceDate = date => new Date(`${date}T12:00:00Z`).toLocaleString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });

/** How far a stock's dip has come today. */
const STEPS = {
  1: (s, low) => `${s} rose 1% above yesterday’s low of ${money(low)}. Now it has to come back to it.`,
  2: (s, low) => `${s} came back to yesterday’s low of ${money(low)}. Now it has to finish a minute above it.`,
  3: (s, low) => `${s} fell 1% below yesterday’s low of ${money(low)}, so the bot won’t buy it on a dip today.`,
};
const step = seen => seen.over ? 3 : seen.touched ? 2 : seen.lifted ? 1 : 0;

function describeTrade(trade) {
  return `${trade.action === "buy" ? "Bought" : "Sold"} ${trade.symbol} at ${money(trade.price)}: ${trade.why === "low retest" ? "it dipped to yesterday’s low and held" : trade.why}.`;
}

// ---------- The clock ----------

const clock = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", hourCycle: "h23", weekday: "short",
  year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });

/** The New York date and the minutes since midnight. `seconds` is a Unix time. */
export function newYork(seconds) {
  const p = Object.fromEntries(clock.formatToParts(new Date(seconds * 1000)).map(x => [x.type, x.value]));
  return { date: `${p.year}-${p.month}-${p.day}`, minutes: +p.hour * 60 + +p.minute, weekend: p.weekday.startsWith("S"),
           weekday: p.weekday.slice(0, 3) };
}

/** 4 PM, or 1 PM on the usual short days, in minutes since midnight. */
export function closingTime({ date, weekday }) {
  const [, month, day] = date.split("-").map(Number);
  const short = (month === 7 && day === 3) || (month === 12 && day === 24)
    || (month === 11 && weekday === "Fri" && day >= 23 && day <= 29);
  return (short ? 13 : 16) * 60;
}

// ---------- One look at the market ----------

/** Changes the account and returns { note, trades, actions }. trades is null when the market is closed. */
export async function look(account, seconds, market) {
  const now = newYork(seconds), closeAt = closingTime(now), trades = [], actions = [];
  const midnight = seconds - seconds % 60 - now.minutes * 60;
  const trade = made => { trades.push(...made); actions.push(...made.map(describeTrade)); };
  const closed = note => ({ note, trades: null });
  if (now.weekend || now.minutes < 9 * 60 + 31 || now.minutes >= closeAt + 10 || account.done === now.date)
    return closed("market closed");

  const prices = {}, closes = {};
  const getPrices = async symbols => {
    for (const [s, p] of Object.entries(await market.prices(symbols))) {
      if (p.time < midnight || !(p.price > 0)) continue;
      prices[s] = p.price; closes[s] = p.previousClose;
    }
  };
  await getPrices([...new Set(["SPY", ...Object.keys(account.shares), ...Object.keys(account.waiting)])]);
  if (!prices.SPY) return closed("no prices for today, so it may be a holiday");
  const owned = Object.keys(account.shares);
  if (owned.filter(s => prices[s]).length < owned.length * 0.9 && now.minutes > 9 * 60 + 40)
    throw new Error("too many prices are missing");

  const newDay = account.day !== now.date;
  if (newDay) {
    for (const s of owned) if (closes[s]) {
      const ratio = splitRatio(account.last[s], closes[s]);
      account.shares[s] *= ratio;
      if (ratio !== 1) actions.push(`${s} split its stock, so the number of shares changed.`);
    }
    account.lows = {};
    account.seen = {};
    account.told = {};
    account.tradesToday = 0;
  }
  Object.assign(account.last, prices);
  if (newDay || (account.stale && now.minutes % 5 === 0)) {
    const list = await market.list(now.date);
    const yesterday = (await market.lastDay("SPY", now.date)).date;
    if (newDay || list.date > account.listDate) {
      const missing = list.stocks.filter(s => !prices[s]);
      if (missing.length) await getPrices(missing);
      Object.assign(account.last, prices);
      if (!account.opened) {                            // first run: own the list, like the daily bot did
        if (list.stocks.filter(s => prices[s]).length < list.stocks.length * 0.9) throw new Error("too many prices are missing");
        trades.push(...changeTo(account, list.stocks, Object.fromEntries(list.stocks.map(s => [s, "already on the list"]))));
        account.opened = seconds; account.spyStart = prices.SPY;
        actions.push(`Opened the account and bought the ${list.stocks.length} stocks already on the list.`);
      }
      const waitedFor = Object.keys(account.waiting);
      startDay(account, list.stocks);
      const joined = Object.keys(account.waiting).filter(s => !waitedFor.includes(s));
      const left = [...account.selling, ...waitedFor.filter(s => !(s in account.waiting))].sort();
      actions.push(`Loaded the stock list from ${niceDate(list.date)}. ` + (joined.length || left.length
        ? `Joined: ${names(joined)}. Left: ${names(left)}.` : "No stock joined or left."));
      account.listDate = list.date;
    }
    account.stale = list.date !== yesterday;            // the daily bot hasn't saved the newest list yet
    if (newDay && account.stale) actions.push("The daily bot hasn’t saved its newest list yet. This bot will keep checking for it.");
    account.day = now.date;
  }

  // Yesterday's low, once a day for each stock it's waiting for
  const waiting = Object.keys(account.waiting);
  await Promise.all(waiting.filter(s => !account.lows[s]).slice(0, 15).map(async s => {
    try { account.lows[s] = (await market.lastDay(s, now.date)).low; } catch { /* tries again next minute */ }
  }));

  // Look for a finished retest
  account.seen ??= {}; account.told ??= {}; account.tradesToday ??= 0;
  const ready = waiting.filter(s => account.lows[s] && prices[s] && !account.seen[s]?.over);
  const room = Math.max(1, MAX_REQUESTS - market.requests()), from = ready.length > room ? (now.minutes * room) % ready.length : 0;
  const dips = [];
  if (now.minutes < closeAt) await Promise.all([...ready.slice(from), ...ready.slice(0, from)].slice(0, room).map(async s => {
    try {
      // Bars older than 5 minutes are final, so they're remembered and not downloaded again
      const seen = account.seen[s] ??= { from: midnight + (9 * 60 + 30) * 60, lifted: false, touched: false, over: false };
      const bars = (await market.minutes(s, seen.from, seconds)).filter(b => b.time >= seen.from && b.time + 60 <= seconds);
      const sofar = { ...seen }, found = bars.find(b => followDip(sofar, b, account.lows[s]));
      if (found && seconds - found.time <= 300) { dips.push(s); return; }      // an older one was missed
      if (!found && step(sofar) > (account.told[s] ?? 0)) actions.push(STEPS[account.told[s] = step(sofar)](s, account.lows[s]));
      for (const b of bars) if (seconds - b.time > 300) { followDip(seen, b, account.lows[s]); seen.from = b.time + 60; }
    } catch { /* tries again next minute */ }
  }));
  for (const s of dips.sort()) {
    delete account.waiting[s];
    delete account.seen[s];
    delete account.told[s];
    trade(changeTo(account, [...Object.keys(account.shares), s], { [s]: "low retest" }));
  }

  // From two minutes before the close: sell what left the list, buy what waited 10 days
  if (now.minutes >= closeAt - 2) {
    trade(endDay(account, prices));
    account.done = now.date;
  }
  const opening = account.opened === seconds ? trades.filter(t => t.why === "already on the list").length : 0;
  account.tradesToday += trades.length - opening;
  if (account.done === now.date) {
    const n = account.tradesToday;
    actions.push(`Finished for the day with ${money(value(account))} and ${n === 0 ? "no trades" : n === 1 ? "1 trade" : `${n} trades`}.`);
  }
  return { note: `owns ${Object.keys(account.shares).length}, waiting for ${Object.keys(account.waiting).length}, ${trades.length} trades`,
           trades, actions, spy: prices.SPY };
}
