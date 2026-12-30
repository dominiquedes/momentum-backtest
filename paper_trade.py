"""Runs the slow version of the strategy forward with fake money.

GitHub runs this file each weekday evening and again the next morning. Each run downloads recent prices,
works through any trading days it hasn't seen yet, and saves the results.
It uses the same rules as momentum.ipynb. No real money and no broker account.
"""
import json
import sys
from pathlib import Path

import pandas as pd

START_MONEY = 100_000
COST = 0.001          # 0.10% of every dollar bought or sold
RESULTS = Path("results")
BENCHMARK_NAME = "All eligible stocks"
WEBSITE = "https://dominiquedes.github.io/momentum-backtest/"


# ---------- The strategy, same rules as momentum.ipynb ----------

def momentum(prices):
    recent = prices.shift(21)
    oldest = prices.shift(252)
    return recent / oldest - 1


def can_buy(volume, join_dates):
    active = (volume > 0).rolling(30).sum() == 30
    joined = pd.DataFrame(
        {s: volume.index >= join_dates[s] for s in volume.columns},
        index=volume.index,
    )
    return active & joined


def choose_stocks(ranks_today, owned):
    """Buy in the top 10%. Keep a stock you already own while it's in the top 20%."""
    buy = ranks_today > 0.9
    keep = ranks_today.index.isin(owned) & (ranks_today > 0.8)
    return sorted(ranks_today.index[buy | keep])


# ---------- The fake account ----------

def turnover(new, old):
    """How much of the account is bought plus sold when moving from old to new."""
    new_share = pd.Series(1 / len(new), index=new) if new else pd.Series(dtype=float)
    old_share = pd.Series(1 / len(old), index=old) if old else pd.Series(dtype=float)
    return new_share.sub(old_share, fill_value=0).abs().sum()


def simulate(prices, volume, join_dates, state):
    """Work through every trading day after the last one saved in state.

    state["days"] holds the lists from the last three trading days. A list made
    after Monday's close is bought at Tuesday's close and earns from Wednesday,
    so today's return belongs to the list from two trading days ago.
    """
    returns = prices.pct_change(fill_method=None)
    mom = momentum(prices)
    eligible = can_buy(volume, join_dates) & mom.notna()
    ranks = mom.where(eligible).rank(axis=1, pct=True)

    last_day = state["days"][-1]["date"]
    for day in prices.index[prices.index > last_day]:
        date = str(day.date())
        before, held, latest = state["days"]

        if state["history"]:                  # the account is open
            row = {"date": date}
            first_day = len(state["history"]) == 1
            for name, key in [("strategy", "picks"), ("benchmark", "eligible")]:
                old = [] if first_day else before[key]
                cost = turnover(held[key], old) * COST
                change = returns.loc[day, held[key]].mean() - cost
                row[name] = state["history"][-1][name] * (1 + change)
                row[name + "_cost"] = state["history"][-1][name] * cost
            state["history"].append(row)
            bought = set(latest["picks"]) - set(held["picks"])
            sold = set(held["picks"]) - set(latest["picks"])
            state["trades"] += [{"date": date, "action": "buy", "symbol": s} for s in sorted(bought)]
            state["trades"] += [{"date": date, "action": "sell", "symbol": s} for s in sorted(sold)]

        today = {
            "date": date,
            "picks": choose_stocks(ranks.loc[day], latest["picks"]),
            "eligible": sorted(eligible.columns[eligible.loc[day]]),
        }
        state["days"] = [held, latest, today]

    if not state["history"]:                  # first run: open the account
        state["history"].append({
            "date": state["days"][-1]["date"],
            "strategy": START_MONEY, "benchmark": START_MONEY,
            "strategy_cost": 0, "benchmark_cost": 0,
        })
    return state


# ---------- Prices ----------

def download_prices(symbols):
    import yfinance as yf

    data = yf.download(symbols, period="2y", auto_adjust=True, group_by="column", progress=False)
    prices = data["Close"].reindex(columns=symbols)
    volume = data["Volume"].reindex(columns=symbols)

    # Leave out today until the market has been closed for a while
    now = pd.Timestamp.now(tz="America/New_York")
    if now.hour < 17:
        before_today = prices.index < pd.Timestamp(now.date())
        prices, volume = prices[before_today], volume[before_today]
    return prices, volume


def only_complete_days(prices, volume, last_day):
    """Stop before the first new day that's missing prices for over 5% of stocks."""
    enough = (prices.notna() & volume.notna()).mean(axis=1) >= 0.95
    new_and_bad = enough.index[(enough.index > last_day) & ~enough]
    if len(new_and_bad):
        print("Prices are incomplete from", new_and_bad[0].date(), "so I stopped there.")
        keep = prices.index < new_and_bad[0]
        prices, volume = prices[keep], volume[keep]
    return prices, volume


# ---------- Saving and showing the results ----------

def load_state():
    path = RESULTS / "state.json"
    if not path.exists():
        path = Path("paper_start.json")       # the slow version's lists up to Dec 18, 2026
    return json.loads(path.read_text())


def draw_chart(history):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    growth = history[["strategy", "benchmark"]].div(history[["strategy", "benchmark"]].iloc[0]) - 1
    now = growth.iloc[-1]
    marker = "o" if len(history) == 1 else None

    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(growth.index, growth["benchmark"], color="#8a8985", linewidth=2, marker=marker,
            label=f"{BENCHMARK_NAME} {now['benchmark']:+.2%}")
    ax.plot(growth.index, growth["strategy"], color="#1d2bd8", linewidth=2, marker=marker,
            label=f"Momentum strategy {now['strategy']:+.2%}")
    ax.set_title(f"Live test with fake money, through {now.name:%B} {now.name.day}, {now.name.year}", loc="left")
    ax.yaxis.set_major_formatter(lambda value, _: "0%" if abs(value) < 1e-9 else f"{value:+.2%}")
    ax.grid(axis="y", color="#e5e5e2")
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.legend(frameon=False)
    ticks = growth.index[:: max(1, len(growth) // 6)]
    ax.set_xticks(ticks, [f"{day:%b} {day.day}" for day in ticks])
    fig.tight_layout()
    fig.savefig(RESULTS / "chart.png", dpi=150)
    plt.close(fig)


def write_page(state, history, warnings):
    now, start = history.iloc[-1], history.iloc[0]
    before, held, latest = state["days"]
    buys = sorted(set(latest["picks"]) - set(held["picks"]))
    sells = sorted(set(held["picks"]) - set(latest["picks"]))
    names = pd.read_csv("data/companies.csv").set_index("symbol")["company"]

    def line(label, key):
        growth = now[key] / start[key] - 1
        drop = (history[key] / history[key].cummax() - 1).min()
        return f"| {label} | ${now[key]:,.0f} | {growth:+.2%} | {drop:.2%} | ${history[key + '_cost'].sum():,.0f} |"

    gap = (now["strategy"] - now["benchmark"]) / START_MONEY * 100
    days = len(history) - 1
    if days == 0:
        summary = "The account just opened. The first result comes after the next trading day."
    else:
        word = "ahead of" if gap >= 0 else "behind"
        summary = f"After {days} trading day{'s' if days != 1 else ''}, the strategy is **{abs(gap):.2f} points {word}** the benchmark."

    page = [
        "# Paper trading results", "",
        f"Last updated with closing prices from **{now.name:%B} {now.name.day}, {now.name.year}**. This is fake money.", "",
        f"The [live page]({WEBSITE}) shows the same results for $10, $100 and $100,000.", "",
        summary, "",
        "| | Value | Return | Worst drop | Trading costs |", "|---|---|---|---|---|",
        line("**Momentum strategy**", "strategy"), line(BENCHMARK_NAME, "benchmark"), "",
    ]
    page += ["![Growth of the strategy and the benchmark over time](chart.png)", ""]
    page += [
        "## Next trades", "",
        "These happen at the next trading day's closing price.", "",
        "- Buy: " + (", ".join(buys) or "nothing"), "- Sell: " + (", ".join(sells) or "nothing"), "",
        f"## Stocks it owns now ({len(held['picks'])})", "",
        "Each one gets an equal share of the money.", "",
        "| Symbol | Company |", "|---|---|",
        *[f"| {s} | {names[s]} |" for s in held["picks"]], "",
    ]
    if warnings:
        page += ["## Check these", "", *[f"- {w}" for w in warnings], ""]
    page += [
        "## Good to know", "",
        "- A few months is too short to show whether a strategy works. This checks that it runs properly on new prices.",
        "- The list of companies is from December 18, 2026, so later changes to the S&P 500 aren't included.",
        "- Every trade costs 0.10%. The small daily trades that keep the shares equal are left out.",
        "- Every past day is in [history.csv](history.csv) and every trade is in [trades.csv](trades.csv).", "",
    ]
    (RESULTS / "README.md").write_text("\n".join(page))


def main():
    RESULTS.mkdir(exist_ok=True)
    state = load_state()
    companies = pd.read_csv("data/companies.csv", parse_dates=["date_added"])
    join_dates = companies.set_index("symbol")["date_added"]

    prices, volume = download_prices(sorted(companies["symbol"]))
    last_day = state["days"][-1]["date"]
    prices, volume = only_complete_days(prices, volume, last_day)
    if len(prices) < 253:
        sys.exit("Not enough prices downloaded. Yahoo may be blocking this run.")

    state = simulate(prices, volume, join_dates, state)
    newest = state["days"][-1]["date"]
    if (pd.Timestamp.now() - pd.Timestamp(newest)).days > 6:
        sys.exit(f"The newest complete prices are from {newest}, which is too old.")

    warnings = []
    recent = prices.pct_change(fill_method=None).tail(5).stack()
    for (day, symbol), move in recent[recent.abs() > 0.5].items():
        warnings.append(f"{symbol} moved {move:+.0%} on {day.date()}. That could be a real move or a company split.")

    history = pd.DataFrame(state["history"]).set_index("date")
    history.index = pd.to_datetime(history.index)
    draw_chart(history)
    write_page(state, history, warnings)
    history.round(4).to_csv(RESULTS / "history.csv")
    pd.DataFrame(state["trades"], columns=["date", "action", "symbol"]).to_csv(RESULTS / "trades.csv", index=False)
    (RESULTS / "state.json").write_text(json.dumps(state, indent=1))
    print(f"Done. Results are up to date through {newest}.")


if __name__ == "__main__":
    main()
