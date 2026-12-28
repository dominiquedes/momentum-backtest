"""Momentum picks, bought on a dip, checked every minute with fake money.

    python minute_bot.py            runs until you stop it with Ctrl+C
    python minute_bot.py --money 100
    python minute_bot.py --replay   tests the same rules on the last 4 weeks

The list of stocks changes once a day, after the close. A new stock on the list
is bought on its first low retest, which is checked every minute. If there is no
retest in 10 trading days, it is bought anyway at the close.

It never sends a real order. It has no broker account.
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from paper_trade import can_buy, choose_stocks, momentum

COST = 0.001          # 0.10% of every dollar bought or sold
NEAR = 0.002          # a retest comes within 0.2% of yesterday's low
LIFT = 0.01           # after being at least 1% above it
STOP = 0.01           # a close 1% below it cancels the retest for that day
WAIT_DAYS = 10
RESULTS = Path("results/minute")
NEW_YORK = "America/New_York"


# ---------- The rules ----------

def find_dip(bars, old_low):
    """The first finished bar today that confirms a retest of yesterday's low, or None."""
    lifted = (bars["High"] >= old_low * (1 + LIFT)).cummax().shift(1, fill_value=False)
    touched = (lifted & (bars["Low"] <= old_low * (1 + NEAR))).cummax()
    failed = (lifted & (bars["Close"] <= old_low * (1 - STOP))).cummax()
    confirmed = touched & ~failed & (bars["Close"] > old_low)
    return confirmed.idxmax() if confirmed.any() else None


def daily_lists(close, volume, join_dates):
    """The momentum list after every close: buy in the top 10%, keep in the top 20%."""
    mom = momentum(close)
    ranks = mom.where(can_buy(volume, join_dates) & mom.notna()).rank(axis=1, pct=True)
    lists, owned = {}, []
    for day, today in ranks.iterrows():
        owned = choose_stocks(today, owned)
        lists[day] = owned
    return lists


class Account:
    """Fake money, split equally between the stocks it owns."""

    def __init__(self, money):
        self.cash, self.shares, self.waiting, self.last, self.trades = float(money), {}, {}, {}, []

    def value(self):
        return self.cash + sum(n * self.last[s] for s, n in self.shares.items())

    def change_to(self, stocks, prices, when, why):
        """Own exactly these stocks, in equal amounts. Costs are paid on everything that is bought or sold."""
        self.last.update({s: float(p) for s, p in prices.items() if p == p})
        stocks = sorted(s for s in stocks if s in self.last)
        value, before = self.value(), {s: n * self.last[s] for s, n in self.shares.items()}
        each = value / len(stocks) if stocks else 0
        traded = sum(abs((each if s in stocks else 0) - before.get(s, 0)) for s in set(stocks) | set(before))
        value -= traded * COST
        for s in sorted(set(stocks) ^ set(before)):
            self.trades.append({"time": str(when), "action": "buy" if s in stocks else "sell", "symbol": s,
                                "price": round(self.last[s], 4), "why": why.get(s, "")})
        self.shares = {s: value / len(stocks) / self.last[s] for s in stocks}
        self.cash = 0.0 if stocks else value

    def start_day(self, new_list):
        self.waiting = {s: self.waiting.get(s, 0) for s in new_list if s not in self.shares}
        self.selling = [s for s in self.shares if s not in new_list]

    def buy_dip(self, symbol, prices, when):
        del self.waiting[symbol]
        self.change_to([*self.shares, symbol], prices, when, {symbol: "low retest"})

    def end_day(self, prices, when, wait_days=WAIT_DAYS):
        self.waiting = {s: days + 1 for s, days in self.waiting.items()}
        late = [s for s, days in self.waiting.items() if days >= wait_days and prices.get(s, np.nan) == prices.get(s)]
        why = {**{s: "left the list" for s in self.selling}, **{s: f"day {wait_days}, no retest" for s in late}}
        self.last.update({s: float(p) for s, p in prices.items() if p == p})
        if late or self.selling:
            keep = [s for s in self.shares if s not in self.selling]
            self.change_to(keep + late, prices, when, why)
        self.waiting = {s: days for s, days in self.waiting.items() if s not in late}


# ---------- Prices from Yahoo ----------

def download_daily(symbols):
    import yfinance as yf

    data = yf.download(symbols, period="2y", auto_adjust=True, progress=False)
    today = pd.Timestamp.now(tz=NEW_YORK).tz_localize(None).normalize()
    data = data[data.index < today]                         # only finished days
    return [data[f].reindex(columns=symbols) for f in ["Close", "Volume", "Low"]]


def download_minutes(symbols, **dates):
    """One-minute bars, as {field: table}. Times are in New York."""
    import yfinance as yf

    data = yf.download(sorted(symbols), interval="1m", auto_adjust=True, progress=False, **(dates or {"period": "1d"}))
    if data.empty:
        return None
    data.index = data.index.tz_convert(NEW_YORK)
    return {f: data[f].reindex(columns=sorted(symbols)) for f in ["Open", "High", "Low", "Close"]}


def one_stock(minutes, symbol):
    return pd.DataFrame({f: table[symbol] for f, table in minutes.items()}).dropna()


def closing_time(day):
    """4 PM, or 1 PM on the usual short days."""
    thanksgiving = pd.date_range(f"{day.year}-11-01", periods=30)
    thanksgiving = thanksgiving[thanksgiving.dayofweek == 3][3]
    short = (day.month, day.day) in [(7, 3), (12, 24)] or day.tz_localize(None).normalize() == thanksgiving + pd.Timedelta(days=1)
    return day.normalize() + pd.Timedelta(hours=13 if short else 16)


# ---------- Every minute ----------

def save(account, state):
    RESULTS.mkdir(parents=True, exist_ok=True)
    keep = {k: getattr(account, k) for k in ["cash", "shares", "waiting", "last", "trades"]}
    selling = getattr(account, "selling", [])
    temporary = RESULTS / "state.tmp"
    temporary.write_text(json.dumps({**state, "account": keep, "selling": selling}, indent=1))
    temporary.replace(RESULTS / "state.json")               # never leaves a half-written file
    pd.DataFrame(account.trades).to_csv(RESULTS / "trades.csv", index=False)


def load(money):
    path = RESULTS / "state.json"
    account, state = Account(money), {"day": None, "done": None, "lows": {}}
    if path.exists():
        saved = json.loads(path.read_text())
        account.__dict__.update(saved.pop("account"))
        account.selling = saved.pop("selling")
        state.update(saved)
    return account, state


def prepare_day(account, state, today):
    print("Getting the daily prices, about a minute...")
    companies = pd.read_csv("data/companies.csv", parse_dates=["date_added"])
    close, volume, low = download_daily(sorted(companies["symbol"]))
    if close.iloc[-1].notna().mean() < 0.95 or (today.tz_localize(None) - close.index[-1]).days > 5:
        raise RuntimeError(f"daily prices through {close.index[-1].date()} are incomplete or too old")
    new_list = daily_lists(close, volume, companies.set_index("symbol")["date_added"])[close.index[-1]]
    if not account.shares and not account.trades:           # first run: own the list, like the paper test did
        minutes = download_minutes(new_list)
        account.change_to(new_list, minutes["Close"].ffill().iloc[-1], pd.Timestamp.now(tz=NEW_YORK).floor("s"),
                          {s: "already on the list" for s in new_list})
    account.start_day(new_list)
    state.update(day=str(today.date()), lows=low.iloc[-1].dropna().to_dict())


def check_now(account, state, now):
    """One look at the market. Returns a line to print."""
    today, close_at = now.normalize(), closing_time(now)
    if now.dayofweek > 4 or not today + pd.Timedelta(hours=9, minutes=31) <= now < close_at or state["done"] == str(today.date()):
        return "market closed"
    watch = {*account.waiting, "SPY"}
    minutes = download_minutes(watch)
    if minutes is None or minutes["Close"].index[-1].normalize() != today:
        return "no prices for today, so it may be a holiday"
    if state["day"] != str(today.date()):
        prepare_day(account, state, today)
        save(account, state)
        return f"new day: owns {len(account.shares)}, waiting for a dip in {len(account.waiting)}, selling {len(account.selling)}"

    dips = []
    for symbol in list(account.waiting):
        bars = one_stock(minutes, symbol)
        bars = bars[(bars.index >= today) & (bars.index + pd.Timedelta(minutes=1) <= now)]      # finished minutes only
        found = find_dip(bars, state["lows"][symbol]) if len(bars) and symbol in state["lows"] else None
        if found is not None and now - found <= pd.Timedelta(minutes=5):                         # an older one was missed
            dips.append(symbol)
    last_look = now >= close_at - pd.Timedelta(minutes=2)
    if dips or last_look:
        prices = download_minutes({*account.shares, *account.waiting})["Close"].ffill().iloc[-1].to_dict()
        for symbol in dips:
            account.buy_dip(symbol, prices, now.floor("s"))
        if last_look:
            account.end_day(prices, now.floor("s"))
            state["done"] = str(today.date())
        save(account, state)
    elif now.minute % 10 == 0:                              # update what the account is worth
        prices = download_minutes(account.shares)["Close"].ffill().iloc[-1]
        account.last.update(prices.dropna().to_dict())
    bought = f", bought {', '.join(dips)}" if dips else ""
    return f"${account.value():,.2f}, owns {len(account.shares)}, waiting for a dip in {len(account.waiting)}{bought}"


def run(money, looks=None):
    account, state = load(money)
    print("Fake money only. Press Ctrl+C to stop.")
    if account.value() < 75:
        print("Careful: this is split between about 70 stocks, so each order is under $1. Most real brokers refuse that.")
    while looks is None or looks > 0:
        now = pd.Timestamp.now(tz=NEW_YORK)
        try:
            print(now.strftime("%b %d %H:%M:%S"), check_now(account, state, now), flush=True)
        except Exception as problem:                         # a failed download shouldn't stop the bot
            print(now.strftime("%b %d %H:%M:%S"), "skipped this minute:", problem, flush=True)
            account, state = load(money)                     # go back to the last saved state
        looks = None if looks is None else looks - 1
        if looks != 0:
            time.sleep(65 - time.time() % 60)                # 5 seconds after the next minute starts


# ---------- Replay the last 4 weeks ----------

def replay_once(minutes, lists, lows, bar_minutes, wait_days, money):
    """bar_minutes: how often it checks for a dip. None means never, so it buys at the first close."""
    days = minutes["Close"].index.normalize().unique()
    filled, account, history, before = minutes["Close"].ffill(), Account(money), [], None
    for day in days:
        earlier = [d for d in lists if d < day.tz_localize(None)]
        in_day = minutes["Close"].index.normalize() == day
        today = {f: table[in_day] for f, table in minutes.items()}
        new_list = lists[earlier[-1]]
        if before is None:
            account.change_to(new_list, today["Open"].bfill().iloc[0], day, {s: "already on the list" for s in new_list})
        account.start_day(new_list)
        before, dips = day, []
        for symbol in account.waiting if bar_minutes else []:
            bars, old_low = one_stock(today, symbol), lows.loc[earlier[-1], symbol]
            if bars.empty:
                continue
            opened = day + pd.Timedelta(hours=9, minutes=30)
            grouped = bars.resample(f"{bar_minutes}min", origin=opened).agg(
                {"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()
            found = find_dip(grouped, old_low)
            later = grouped.index[grouped.index > found] if found is not None else []
            if len(later):
                dips.append((later[0], symbol, grouped.loc[later[0], "Open"]))
        for when, symbol, price in sorted(dips):
            account.buy_dip(symbol, {**filled.loc[:when].iloc[-1].to_dict(), symbol: price}, when)
        account.end_day(filled[in_day].iloc[-1].to_dict(), filled.index[in_day][-1], wait_days)
        history.append((day.date(), account.value()))
    return account, pd.Series(dict(history))


def replay(money):
    companies = pd.read_csv("data/companies.csv", parse_dates=["date_added"])
    close, volume, low = download_daily(sorted(companies["symbol"]))
    lists = daily_lists(close, volume, companies.set_index("symbol")["date_added"])
    today = pd.Timestamp.now(tz=NEW_YORK).tz_localize(None).normalize()
    start = today - pd.Timedelta(days=28)
    symbols = {s for day, stocks in lists.items() if day >= start - pd.Timedelta(days=7) for s in stocks}
    print(len(symbols), "stocks were on the list. Getting their one-minute prices...")
    parts = []
    while start < today:                                     # Yahoo gives at most a week at a time
        end = min(start + pd.Timedelta(days=7), today)
        parts.append(download_minutes(symbols, start=start.date(), end=end.date()))
        start = end
    minutes = {f: pd.concat([p[f] for p in parts if p]) for f in ["Open", "High", "Low", "Close"]}

    versions = {"buy right away": (None, 1), "check every hour": (60, WAIT_DAYS), "check every 5 minutes": (5, WAIT_DAYS),
                "check every minute": (1, WAIT_DAYS)}
    ran = {name: replay_once(minutes, lists, low, *settings, money) for name, settings in versions.items()}
    rows, normal = [], None
    for name, (account, history) in ran.items():
        bought = pd.DataFrame([t for t in account.trades if t["action"] == "buy" and t["why"] != "already on the list"])
        if normal is None:
            normal = bought.drop_duplicates("symbol").set_index("symbol")["price"]
        both = bought.drop_duplicates("symbol").set_index("symbol")["price"]
        rows.append({"version": name, "start": money, "end": round(history.iloc[-1], 2), "change": history.iloc[-1] / money - 1,
                     "new stocks bought": len(bought), "bought on a dip": int((bought["why"] == "low retest").sum()),
                     "price against buying right away": (both / normal - 1).mean(), "still waiting": len(account.waiting)})
    results = pd.DataFrame(rows)
    results.round(6).to_csv("minute_replay_results.csv", index=False)
    print(minutes["Close"].index[0].date(), "to", minutes["Close"].index[-1].date(), f"({len(history)} trading days)")
    print(results.to_string(index=False))
    return minutes, lists, low, ran


if __name__ == "__main__":
    options = argparse.ArgumentParser()
    options.add_argument("--money", type=float, default=100_000)
    options.add_argument("--replay", action="store_true")
    options.add_argument("--looks", type=int, help="stop after this many looks")
    options = options.parse_args()
    if options.replay:
        replay(options.money)
    else:
        run(options.money, options.looks)
